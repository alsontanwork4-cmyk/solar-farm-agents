import json
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.manager_contracts import PlanningForecast, PlanningPolicy, PublishedRain
from backend.platform_config import PlatformLimits
from backend.recovery_contracts import RecoveryCheck, RecoveryComponentProtocol
from backend.replay_fixture import ReplayFixture, StringWindow
from tests.test_case_queue import replay_to
from tests.test_events import replay, serve
from tests.test_inspection_jobs import eventually, workflow_proxy
from tests.test_platform_diagnosis import FIXTURE, GAP_FIXTURE, answer_response, assessment, result_from, scope_proxy, tool_response
from tests.test_recovery_numerics import samples, source
from tests.test_recovery_workflow import prepare, receipt
from tests.test_replay import WallClock, clock, command

STRING_FIXTURE = FIXTURE.model_copy(update={"string_windows": (
    StringWindow(asset_id="B02-I03-M01-S01", start_tick=512, end_tick=900, transmission=0.79),
)})
# Persistent array loss with a healthy neighbor at the canonical viewpoint.
# These inputs are evaluator-only. Roles see committed readings and captures.
SURFACE_FIXTURE = ReplayFixture(clouds=False, weather_gaps=(), string_windows=tuple(
    StringWindow(asset_id=f"B02-I03-M{mppt:02}-S{string:02}", start_tick=512, end_tick=900,
                 transmission=0.74)
    for mppt in range(1, 11) for string in (1, 2) if (mppt, string) != (4, 2)
))


def decision_reply(body, option_id="wait", **updates):
    estimate = result_from(body)["data"]
    return {
        "option_id": option_id, "estimate_id": estimate["id"],
        "evidence_ids": estimate["evidence_ids"][:1],
        "rationale": "The present evidence does not justify the cost of a field visit.",
        "unresolved_questions": ["Will the qualified loss persist under comparable conditions?"],
        "authorization": None, **updates,
    }


def field_reply(body, action, **changes):
    estimate = result_from(body)["data"]
    option = next(item for item in estimate["options"] if item.get("action") == action)
    grant = {
        "target_id": option["target_id"], "quantity": 1, "quote_version": option["quote_version"],
        "cost_cap_usd": option["quote_usd"], "expires_in_farm_minutes": 90,
        "case_revision": estimate["case_revision"], "recovery_contract_id": None, **changes,
    }
    return decision_reply(body, option["id"], authorization=grant,
                          rationale="Compare both string currents at the affected input under a common operating point.")


def use_manager(reply):
    async def proxy(request):
        body = json.loads(request.content)
        if not body["instructions"].startswith("FARM MANAGER DECISION"):
            return await workflow_proxy(request)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(3, "compare_action_options")
        return answer_response(4, reply(body))
    return proxy


def test_platform_then_manager_records_a_finite_wait_without_idle_inference(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        if not body["instructions"].startswith("FARM MANAGER DECISION"):
            requests.append("platform")
            return await workflow_proxy(request)
        requests.append("manager")
        assert {tool["name"] for tool in body["tools"]} == {"compare_action_options", "get_inspection_catalog"}
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(3, "compare_action_options")
        options = result_from(body)["data"]["options"]
        ground = next(item for item in options if item["id"] == "ground_visual:B02-I03")
        assert "mapped sample" in ground["evidence_condition"]
        assert "cooling and connections require separate evidence" in ground["evidence_condition"]
        return answer_response(4, decision_reply(body))

    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
                               platform_transport=httpx.MockTransport(proxy), manager_enabled=True)) as client:
        replay_to(client, wall, 513)
        assert requests == []
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        detail = eventually(lambda: client.get(f"/api/cases/{case_id}").json(),
                            lambda view: bool(view.get("decisions")))
        decision, = detail["decisions"]
        assert decision["author_id"] == "farm_manager"
        assert decision["option_id"] == "wait"
        assert decision["next_trigger"]["due_at_farm"].startswith("2026-12-03T09:47")
        assert decision["estimate"]["id"] == decision["estimate_id"]
        assert decision["estimate"]["comparison"]["version"] == "export-counterfactual-v3"
        assert detail["tasks"][1]["runtime_observed"]["tools"][0]["operation"] == "compare_action_options"
        replay_to(client, wall, 519)
        assert requests == ["platform", "platform", "manager", "manager"]
        assert len(client.get(f"/api/cases/{case_id}").json()["decisions"]) == 1


def test_manager_objective_flows_through_scoped_field_ops_then_platform(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    proxy = use_manager(lambda body: field_reply(body, "string_current_clamp"))
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=STRING_FIXTURE,
                               platform_transport=httpx.MockTransport(proxy), manager_enabled=True)) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        detail = lambda: client.get(f"/api/cases/{case_id}").json()
        inspections = lambda: client.get(f"/api/cases/{case_id}/inspections").json()
        booked = eventually(inspections, lambda view: bool(view["jobs"]))
        assignment, = booked["assignments"]
        decision, = detail()["decisions"]
        assert assignment["id"] == decision["assignment_id"]
        assert assignment["origin"] == assignment["authorized_by"] == "farm_manager"
        assert assignment["allowed_types"] == ["string_current_clamp"]
        assert assignment["target_ids"] == ["B02-I03-M01"]
        assert assignment["evidence_condition"] and assignment["completion_condition"]
        assert decision["next_trigger"]["kind"] == "inspection_result"
        assert detail()["stage"] == "awaiting_work"
        replay_to(client, wall, 515)
        assert detail()["stage"] == "work_in_progress"
        replay_to(client, wall, 545)
        view = eventually(detail, lambda value: any(task["kind"] == "inspection_synthesis" and task["state"] == "done"
                                                     for task in value["tasks"]))
        assert view["stage"] == "decision_ready"
        assert inspections()["jobs"][0]["charged_usd"] == 80
        assert inspections()["jobs"][0]["evidence"]["readings"][0]["unit"] == "A"
        replay_to(client, wall, 546)
        assert len(detail()["decisions"]) == 1


def test_live_surface_fixture_produces_a_compatible_scoped_capture(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    proxy = use_manager(lambda body: field_reply(body, "ground_visual"))
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=SURFACE_FIXTURE,
                               platform_transport=httpx.MockTransport(proxy), manager_enabled=True)) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        inspections = lambda: client.get(f"/api/cases/{case_id}/inspections").json()
        eventually(inspections, lambda view: bool(view["jobs"]))
        eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 535)
        job, = inspections()["jobs"]
        assert job["status"] == "completed", job["problem"]
        assert job["evidence"]["capture"]["asset_ids"] == ["B02-I03-M04-S01"]
        assert job["evidence"]["capture"]["reference_asset_id"] == "B02-I03-M04-S02"
        assert len(job["evidence"]["covered_asset_ids"]) == 26


@pytest.mark.parametrize(("action", "changes", "code"), [
    ("string_current_clamp", {"cost_cap_usd": 2_001}, "quote_invalid"),
    ("string_current_clamp", {"quantity": 2}, "quote_invalid"),
    ("string_current_clamp", {"target_id": "B04-I03-M04"}, "out_of_scope"),
    ("string_current_clamp", {"case_revision": 1}, "superseded"),
    ("inverter_cooling_service", {}, "recovery_contract_required"),
    ("inverter_cooling_service", {"recovery_contract_id": "forged-recovery"}, "recovery_contract_required"),
])
def test_rejected_manager_objectives_leave_no_grant_or_job(tmp_path, monkeypatch, action, changes, code):
    scope_proxy(monkeypatch)
    proxy = use_manager(lambda body: field_reply(body, action, **changes))
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=STRING_FIXTURE,
                               platform_transport=httpx.MockTransport(proxy), manager_enabled=True)) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        view = eventually(lambda: client.get(f"/api/cases/{case_id}").json(),
                          lambda value: value["tasks"][-1]["state"] in ("blocked", "cancelled"))
        assert view["tasks"][-1]["last_outcome"]["code"] == code
        inspections = client.get(f"/api/cases/{case_id}/inspections").json()
        assert inspections["assignments"] == inspections["jobs"] == view["decisions"] == []


def test_due_fixture_and_operator_requests_deduplicate_through_http_and_sse(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    path = tmp_path / "farm.sqlite3"
    app = create_app(
        path, monotonic=wall, replay_fixture=FIXTURE, manager_enabled=True,
        platform_transport=httpx.MockTransport(use_manager(decision_reply)),
        manager_policy=PlanningPolicy(version="short-manager-test-v1", reconsider_minutes=5),
    )
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        url = f"/api/cases/{case_id}"
        view = lambda: client.get(url).json()
        first = eventually(view, lambda value: len(value["decisions"]) == 1)["decisions"][0]
        assert first["next_trigger"]["cadence_version"] == "short-manager-test-v1"
        replay_to(client, wall, 518)
        assert len(view()["decisions"]) == 1
        due = replay_to(client, wall, 519)
        second = eventually(view, lambda value: len(value["decisions"]) == 2)["decisions"][-1]
        assert second["decided_at_farm"] == due["farm_time"] == first["next_trigger"]["due_at_farm"]
        assert second["estimate_id"] != first["estimate_id"]
        request = {"run_id": due["run_id"], "replay_version": due["version"],
                   "case_revision": view()["revision"], "command_id": "review-request"}
        assert client.post(url + "/decisions", params={"demo_persona_id": "bob"}, json=request).status_code == 403
        posted = client.post(url + "/decisions", json=request)
        assert posted.status_code == 202
        third = eventually(view, lambda value: len(value["decisions"]) == 3)["decisions"][-1]
        assert third["task_id"] == posted.json()["id"]
        assert client.post(url + "/decisions", json=request).json()["id"] == third["task_id"]
        assert client.post(url + "/decisions", json={**request, "case_revision": 1}).status_code == 409
        assert len(view()["decisions"]) == 3
    with serve(create_app(path, monotonic=wall, platform_enabled=False)) as port:
        result_events = [event for event in replay(port) if event["kind"] == "case.manager_decision"
                         and event["payload"].get("manager_decision_id")]
        assert [event["payload"]["manager_decision_id"] for event in result_events] == [
            first["id"], second["id"], third["id"],
        ]
        assert [event["id"] for event in replay(port, last_id=result_events[0]["id"])
                if event["payload"].get("manager_decision_id")] == [event["id"] for event in result_events[1:]]


@pytest.mark.parametrize("foreign_tool", ["request_inspection", "get_selected_frames"])
def test_manager_cannot_access_effectful_or_image_tools(tmp_path, monkeypatch, foreign_tool):
    scope_proxy(monkeypatch)

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("FARM MANAGER DECISION"):
            return tool_response(3, foreign_tool)
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE, manager_enabled=True,
        platform_transport=httpx.MockTransport(proxy),
    )) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        view = eventually(lambda: client.get(f"/api/cases/{case_id}").json(),
                          lambda value: value["tasks"][-1]["state"] == "blocked")
        task = view["tasks"][-1]
        assert task["last_outcome"]["code"] == "out_of_scope"
        assert task["runtime_observed"]["tools"][0]["status"] == "refused"
        assert task["runtime_observed"]["requests"][0]["image_count"] == 0
        assert view["decisions"] == []


def test_manager_shares_existing_case_lifetime_allowance_across_reset(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    reply = use_manager(decision_reply)
    calls = []

    async def proxy(request):
        calls.append(request)
        return await reply(request)

    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE, manager_enabled=True,
        platform_transport=httpx.MockTransport(proxy), platform_limits=PlatformLimits(case_starts=1),
    )) as client:
        replay_to(client, wall, 514)
        case = client.get("/api/cases").json()["cases"][0]
        detail = eventually(lambda: client.get(f"/api/cases/{case['id']}").json(),
                            lambda value: value["tasks"][-1]["state"] == "blocked")
        assert detail["tasks"][-1]["last_outcome"]["code"] == "case_limit"
        assert len(calls) == 2
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        reset = client.get("/api/cases").json()["cases"][0]
        assert reset["id"] != case["id"] and reset["budget_id"] == case["budget_id"]
        detail = eventually(lambda: client.get(f"/api/cases/{reset['id']}").json(),
                            lambda value: value["tasks"][0]["state"] == "blocked")
        assert detail["tasks"][0]["last_outcome"]["code"] == "case_limit"
        assert len(calls) == 2
        assert client.get(f"/api/cases/{case['id']}").status_code == 404


def test_failed_field_step_escalates_once_and_manager_rejection_counts_toward_breaker(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    manager_proxy = use_manager(lambda body: field_reply(body, "string_current_clamp"))
    manager_calls = []

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER"):
            return tool_response(1, "get_selected_frames")
        if body["instructions"].startswith("FARM MANAGER DECISION"):
            manager_calls.append(body)
        return await manager_proxy(request)
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=STRING_FIXTURE, manager_enabled=True,
        platform_transport=httpx.MockTransport(proxy),
    )) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        url = f"/api/cases/{case_id}"
        view = lambda: client.get(url).json()
        detail = eventually(view, lambda value: any(task["manager_trigger"] == "escalation" and task["state"] == "blocked"
                                                     for task in value["tasks"]))
        escalation, = [task for task in detail["tasks"] if task["manager_trigger"] == "escalation"]
        assert escalation["last_outcome"]["code"] == "failed_prerequisite"
        assert len(detail["decisions"]) == 1
        assert len(manager_calls) == 4
        inspections = client.get(url + "/inspections").json()
        assert len(inspections["assignments"]) == 1 and inspections["jobs"] == []
        quote = clock(client)
        response = client.post(url + "/decisions", json={
            "run_id": quote["run_id"], "replay_version": quote["version"],
            "case_revision": detail["revision"], "command_id": "retry-after-field-and-manager-failure",
        })
        assert response.status_code == 202
        task_id = response.json()["id"]
        detail = eventually(view, lambda value: any(task["id"] == task_id and task["state"] == "blocked"
                                                     for task in value["tasks"]))
        denied = next(task for task in detail["tasks"] if task["id"] == task_id)
        assert denied["last_outcome"]["code"] == "failure_breaker"
        assert denied["runtime_observed"] is None
        assert len(manager_calls) == 4


@pytest.mark.parametrize("mode", ["valid", "partial"])
def test_manager_closure_uses_current_solar_recovery_verdict_and_exact_footprint(tmp_path, monkeypatch, mode):
    scope_proxy(monkeypatch)

    def reply(body):
        estimate = result_from(body)["data"]
        if not any(item["id"] == "close" for item in estimate["options"]):
            return decision_reply(body)
        verdict_id = next(item for item in estimate["evidence_ids"] if item.endswith(":verdict"))
        return decision_reply(body, "close", evidence_ids=[verdict_id],
                              rationale="The current preregistered recovery verification passed on its recorded footprint.")

    manager_proxy = use_manager(reply)

    async def proxy(request):
        body = json.loads(request.content)
        content = body["input"][0]["content"]
        if isinstance(content, str) and content.startswith("Interpret this committed case checkpoint."):
            verification = json.loads(content.split("\n", 1)[1])["verification"]
            return answer_response(1, {
                "contract_id": verification["contract_id"], "verdict_id": verification["verdict_id"],
                "calculation_id": verification["calculation"]["id"], "finding": verification["allowed_finding"],
                "evidence_ids": [verification["verdict_id"]],
                "next_test": next(iter(verification["allowed_next_tests"]), None),
            })
        return await manager_proxy(request)

    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE, manager_enabled=True,
                     platform_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        case = client.get("/api/cases").json()["cases"][0]
        view = lambda: client.get(f"/api/cases/{case['id']}").json()
        eventually(view, lambda value: len(value["decisions"]) == 1)
        now = datetime.fromisoformat(replay_to(client, wall, 545)["farm_time"])
        config = {}
        if mode == "partial":
            component = source(
                "clamp", "component_test", asset="B02-I03-M01", measurement="dc_pi",
                component_protocol=RecoveryComponentProtocol(check="string-current", unit="A", lower=4, upper=6),
            ).model_copy(update={"run_id": case["run_id"]})
            app.state.recovery.ingest(case["run_id"], sources=(component,))
            config = dict(asset_id="B02-I03-M01", measurement="dc_pi", required_checks=["string-current"],
                          component_source_ids=[component.id])
        registered, post = prepare(app.state.recovery, case, now, **config)
        service = receipt(now, asset=registered.contract.draft.asset_id)
        replay_to(client, wall, 548)
        app.state.recovery.record_return(case["run_id"], registered.contract.id, service)
        replay_to(client, wall, 568)
        start = service.returned_to_service_at + timedelta(minutes=5)
        observed = samples(post, [.96] * 15, start)
        checks = ()
        if mode == "partial":
            current_sample, = samples(component, [.05], start)
            current_sample = current_sample.model_copy(update={"id": "manager-fixture-current"})
            observed += (current_sample,)
            checks = (RecoveryCheck(
                id="manager-fixture-clamp", check="string-current", run_id=case["run_id"], asset_id="B02-I03-M01",
                farm_time=start, outcome="pass", evidence_id=current_sample.id,
            ),)
        app.state.recovery.ingest(case["run_id"], observations=observed, checks=checks, contract_id=registered.contract.id)
        detail = eventually(view, lambda value: any(
            task["id"] == registered.contract.id + ":decision" and task["state"] in ("done", "blocked")
            for task in value["tasks"]
        ))
        current = next(task for task in detail["tasks"] if task["id"] == registered.contract.id + ":decision")
        if mode == "valid":
            assert detail["stage"] == "resolved"
            assert detail["decisions"][-1]["next_trigger"]["kind"] == "closed"
            assert detail["decisions"][-1]["evidence_ids"] == [detail["recovery"][-1]["verdict"]["id"]]
        else:
            assert detail["stage"] == "decision_ready"
            assert current["last_outcome"]["code"] == "closure_held"
            assert "only part" in current["last_outcome"]["detail"]
        assert detail["recovery"][0]["verdict"]["window"]["status"] == "recovered"


def test_valid_contract_still_cannot_dispatch_an_unimplemented_service(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    contract_id = None

    def reply(body):
        if contract_id is None:
            return decision_reply(body)
        return field_reply(body, "inverter_cooling_service", recovery_contract_id=contract_id)

    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE, manager_enabled=True,
                     platform_transport=httpx.MockTransport(use_manager(reply)))
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        url = f"/api/cases/{case_id}"
        view = lambda: client.get(url).json()
        eventually(view, lambda value: bool(value["decisions"]))
        current = replay_to(client, wall, 545)
        registered, _ = prepare(app.state.recovery, view(), datetime.fromisoformat(current["farm_time"]))
        contract_id = registered.contract.id
        assert app.state.recovery.authorize_restoration(current["run_id"], contract_id, "B02-I03") == registered.contract
        response = client.post(url + "/decisions", json={
            "run_id": current["run_id"], "replay_version": current["version"],
            "case_revision": view()["revision"], "command_id": "service-evaluation",
        })
        assert response.status_code == 202
        detail = eventually(view, lambda value: value["tasks"][-1]["state"] == "blocked")
        assert detail["tasks"][-1]["last_outcome"]["code"] == "restoration_unavailable"
        inspections = client.get(url + "/inspections").json()
        assert inspections["assignments"] == inspections["jobs"] == []
        assert detail["recovery"][-1]["state"] == "registered"


def test_scoped_published_forecast_keeps_issue_horizon_and_quality(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    issued = datetime.fromisoformat("2026-12-02T09:00:00+08:00")
    forecast = PlanningForecast(
        source_id="illustrative-public-bulletin", issued_at=issued,
        valid_through=issued + timedelta(hours=12), quality="uncertain",
        rain=(PublishedRain(at_farm=issued + timedelta(hours=6), partial_cleaning=(0, 0.20, 0.45)),),
    )
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE, manager_enabled=True,
        platform_transport=httpx.MockTransport(use_manager(decision_reply)), manager_policy=PlanningPolicy(forecast=forecast),
    )) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        view = eventually(lambda: client.get(f"/api/cases/{case_id}").json(), lambda value: bool(value["decisions"]))
        estimate = view["decisions"][0]["estimate"]
        assert estimate["forecast"] == forecast.model_dump(mode="json")
        assert estimate["comparison"]["horizon_hours"] == 90 * 24
        assert "extrapolation" in estimate["assumptions"][-1]


def test_healthy_platform_minutes_before_a_coverage_gap_do_not_prove_zero_loss(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    manager_proxy = use_manager(decision_reply)

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("FARM MANAGER DECISION"):
            return await manager_proxy(request)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "estimate_expected_output")
        result = result_from(body)
        assert any(row["eligibility"] == "eligible" for row in result["data"]["minutes"])
        assert result["data"]["minutes"][-1]["eligibility"] == "unavailable_or_unaligned_inputs"
        return answer_response(2, assessment(result["evidence_id"]))

    wall = WallClock()
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=GAP_FIXTURE, manager_enabled=True,
        platform_transport=httpx.MockTransport(proxy),
    )) as client:
        replay_to(client, wall, 513)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        view = eventually(lambda: client.get(f"/api/cases/{case_id}").json(), lambda value: bool(value["decisions"]))
        chosen = view["decisions"][0]
        service = next(item for item in chosen["estimate"]["comparison"]["options"]
                       if item["id"] == "inverter_cooling_service:B02-I03")
        assert service["missing_fields"] and service["recoverable_export_kwh"] is None
        assert service["net_usd"] is None
        assert service["future_cost_usd"] == 250


DECISION_SECTIONS = {
    "soiling": "For cleaning, compare the forecast",
    "string-mppt": "For a localized MPPT deficit",
    "inverter": "For an isolated inverter trip",
    "coverage": "For a coverage gap under otherwise normal operation",
}


@pytest.mark.parametrize(("fixture", "tick"), [(FIXTURE, 514), (GAP_FIXTURE, 513)], ids=["array-loss", "coverage-gap"])
def test_manager_reads_only_the_decision_guide_for_its_case_playbook(tmp_path, monkeypatch, fixture, tick):
    import sqlite3

    scope_proxy(monkeypatch)
    seen = []
    manager_proxy = use_manager(decision_reply)

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("FARM MANAGER DECISION"):
            seen.append(body["instructions"])
            return await manager_proxy(request)
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture,
                               platform_transport=httpx.MockTransport(proxy), manager_enabled=True)) as client:
        replay_to(client, wall, tick)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        eventually(lambda: client.get(f"/api/cases/{case_id}").json(), lambda view: bool(view.get("decisions")))
    with sqlite3.connect(tmp_path / "farm.sqlite3") as db:
        playbook, = db.execute("""SELECT p.playbook FROM platform_roots p JOIN case_tasks t ON t.id = p.task_id
                                  WHERE t.case_id = ? AND p.playbook != 'manager_decision'""", (case_id,)).fetchone()
    assert seen
    for name, sentence in DECISION_SECTIONS.items():
        assert (sentence in seen[0]) == (name == playbook), (playbook, name)
    assert "You coordinate the investigation and own the next decision." in seen[0]


def test_manager_without_a_platform_playbook_reads_every_decision_guide():
    from backend.manager_guides import decision_guides

    text = decision_guides(None)
    assert all(sentence in text for sentence in DECISION_SECTIONS.values())
    assert DECISION_SECTIONS["inverter"] in decision_guides("inverter")
    assert decision_guides("weather") == ""
