import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from tests.test_case_queue import replay_to
from tests.test_replay import WallClock, clock, observations


INVERTER = "B02-I01"
PEER = "B02-I02"


def test_authored_trip_routes_one_local_case_with_observed_operating_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv("SOLAR_DEMO_SCENARIO", "inverter-trip")
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, platform_enabled=False)) as client:
        assert clock(client)["scenario_id"] == "inverter-trip"
        replay_to(client, wall, 514)
        case, = client.get("/api/cases").json()["cases"]
        assert case["asset_id"] == INVERTER
        assert case["category"] == "equipment"
        detail = client.get(f"/api/cases/{case['id']}").json()
        assert detail["tasks"][0]["recipient"] == "platform_engineer"
        actual, healthy = observations(client, INVERTER), observations(client, PEER)
        assert actual["dc_power"]["value"] == actual["ac_power"]["value"] == 0
        assert actual["state"]["value"] == "Tripped"
        assert actual["alarm"]["value"] == "Overtemperature trip"
        assert actual["temperature"]["value"] - healthy["temperature"]["value"] > 20
        assert healthy["ac_power"]["value"] > 70
        assert "cooling_restriction" not in str(detail)


def test_service_catalog_quotes_exact_inverter_units():
    from backend.inspection_jobs_catalog import CATALOG, RESTORATION_UNITS

    for action, minutes, price in (("inverter_reset", 15, 50), ("inverter_cooling_service", 90, 250),
                                   ("inverter_component_repair", 180, 900)):
        quote = CATALOG[action]
        assert RESTORATION_UNITS[action] == "inverter"
        assert (quote.farm_minutes, quote.cost_usd, quote.resource, quote.isolation) == (minutes, price, "crew", True)


def controlled_policy(action="inverter_cooling_service", *, try_close=False):
    import json

    from tests.test_inspection_jobs import intent
    from tests.test_manager_decisions import decision_reply
    from tests.test_platform_diagnosis import answer_response, assessment, tool_response
    from tests.test_soiling_loop import output_json

    async def proxy(request):
        body = json.loads(request.content)
        instructions = body["instructions"]
        data = output_json(body)
        outputs = [item for item in body["input"] if item.get("type") == "function_call_output"]
        assert all(term not in str(body["input"]) for term in ("cooling_restriction", "component_defect", "inverter_faults"))
        if instructions.startswith("FARM MANAGER DECISION"):
            if not data:
                return tool_response(1, "compare_action_options")
            facts = json.loads(body["input"][0]["content"])
            if verification := facts.get("verification"):
                return answer_response(2, decision_reply(
                    body, "close" if try_close or verification["verdict"] == "recovered" else "request_evidence",
                    evidence_ids=verification["evidence_ids"][:1],
                ))
            if facts.get("holds") or facts.get("inspection_synthesis") and not facts.get("recovery_contract"):
                return answer_response(2, decision_reply(body, "request_evidence"))
            chosen = action if facts.get("recovery_contract") else "ground_visual"
            estimate = data["data"]
            option = next(row for row in estimate["options"] if row["id"] == f"{chosen}:{INVERTER}")
            assert option["implemented"] and not option.get("unavailable_reason"), option
            return answer_response(2, decision_reply(body, option["id"], authorization={
                "target_id": INVERTER, "quantity": 1, "quote_version": option["quote_version"],
                "cost_cap_usd": option["quote_usd"], "expires_in_farm_minutes": 200 if chosen == action else 30,
                "case_revision": estimate["case_revision"], "recovery_contract_id": option.get("recovery_contract_id"),
            }))
        if instructions.startswith("INSPECTION ORDER"):
            order = intent(body)
            if data is None or len(outputs) == 1 and order["inspection_type"] == action:
                return tool_response(3 + len(outputs), "request_inspection", json.dumps(order))
            if len(outputs) == 2:
                original = output_json({"input": [outputs[0]]})
                assert original["data"]["job_id"] == data["data"]["job_id"]
            return answer_response(5, {"job_id": data["data"]["job_id"]})
        if instructions.startswith(("INSPECTION INTERPRETATION", "INSPECTION SYNTHESIS")):
            if data is None:
                return tool_response(6, "read_inspection_evidence")
            original = output_json({"input": [outputs[0]]})
            assert original["data"]["images"] == []
            assert "inverter_test_readings" in original["data"]["allowed_claim_assets"]
            if instructions.startswith("INSPECTION SYNTHESIS"):
                if len(outputs) == 1:
                    return tool_response(7, "get_recovery_inputs")
                if len(outputs) == 2 and data["data"]["drafts"]:
                    draft = next(row for row in data["data"]["drafts"] if row["service_target"]["action"] == action)
                    return tool_response(8, "register_recovery_contract", json.dumps(draft))
                assert data["status"] == "ok", data
            return answer_response(9, {"evidence_id": original["evidence_id"], "disposition": "scoped_observation",
                                       "claims": [{"kind": "inverter_test_readings", "asset_ids": [INVERTER]}]})
        if instructions.startswith("Act as Platform Engineer. Interpret"):
            state = json.loads(body["input"][0]["content"].split("\n", 1)[1])["verification"]
            return answer_response(10, {
                "contract_id": state["contract_id"], "verdict_id": state["verdict_id"],
                "calculation_id": state["calculation"]["id"], "finding": state["allowed_finding"],
                "evidence_ids": [state["verdict_id"]], "next_test": next(iter(state["allowed_next_tests"]), None),
            })
        if data is None:
            return tool_response(11, "compare_peers")
        snapshot = data["data"]["operating_snapshots"][-1]
        assert snapshot["controller"]["value"] == "Normal"
        assert snapshot["export_limit"]["unit"] == "kW"
        assert {row["sample"].rsplit(":", 1)[1] for row in snapshot["inverters"][INVERTER]} == {
            "dc_power", "ac_power", "temperature", "state", "alarm",
        }
        result = assessment(data["evidence_id"])
        result["findings"] = "A single inverter is deficient. Check its scoped panel test and aligned operating point."
        return answer_response(12, result)
    return proxy


def test_matching_cooling_service_uses_ground_readings_exact_quote_and_independent_verification(tmp_path, monkeypatch):
    from datetime import datetime

    import httpx

    from backend.recovery_contracts import RecoveryCheck, RecoveryObservation
    from backend.recovery_store import RecoveryConflict
    from backend.replay_fixture import InverterFault, inverter_trip_demo
    from backend.solar_day import END_TICK
    from tests.test_inspection_jobs import eventually
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    wall = WallClock()
    original, = inverter_trip_demo().inverter_faults
    fixture = inverter_trip_demo(power_noise=0, inverter_faults=(
        original.model_copy(update={"end_tick": 2500}),
        InverterFault(asset_id=INVERTER, start_tick=2600, end_tick=END_TICK + 1, condition="component_defect"),
    ))
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture,
                     platform_transport=httpx.MockTransport(controlled_policy()), manager_enabled=True)
    with TestClient(app) as client:
        replay_to(client, wall, 512)
        case, = client.get("/api/cases").json()["cases"]
        path = f"/api/cases/{case['id']}"
        detail = lambda: client.get(path).json()
        work = lambda: client.get(path + "/inspections").json()
        eventually(work, lambda item: len(item["jobs"]) == 1)
        eventually(lambda: clock(client), lambda item: not item.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 533)
        job = eventually(work, lambda item: len(item["jobs"]) == 2, seconds=12)["jobs"][-1]
        assert job["quote"]["inspection_type"] == "inverter_cooling_service" and job["target_id"] == INVERTER
        order = next(row for row in detail()["decisions"] if row["assignment_id"] == job["assignment_id"])
        value = next(row for row in order["estimate"]["comparison"]["options"] if row["id"] == order["option_id"])
        assert value["downtime_export_kwh"] == 0
        freeze, = detail()["recovery"]
        assert freeze["state"] == "registered"
        assert freeze["contract"]["draft"]["asset_id"] == INVERTER
        assert freeze["contract"]["pi_before"] == 0
        assert freeze["contract"]["pi_ref"] == pytest.approx(1, abs=.015)
        contract = freeze["contract"]
        component = next(row for row in contract["sources"] if row["kind"] == "component_test")
        reserved_id = f"{job['id']}:evidence:inverter-airflow"
        substituted = RecoveryObservation(
            id=reserved_id, source_id=contract["draft"]["post_source_ids"][0], run_id=job["run_id"],
            asset_id=INVERTER, farm_time=clock(client)["farm_time"], measured=0.42, expected=1.0,
            poa_wm2=450, poa_reference_id=component["poa_reference_id"], poa_quality="trusted",
            quality="usable", regime="normal", correlation_group="old-ground-test", clipped=False, curtailed=False,
        )
        with pytest.raises(RecoveryConflict, match="committed repair reading"):
            app.state.recovery.ingest(job["run_id"], observations=(substituted,))
        eventually(lambda: clock(client), lambda item: not item.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 534)
        assert work()["jobs"][-1]["status"] == "attending"
        assert observations(client, INVERTER)["state"]["value"] == "Service isolation"
        assert observations(client, PEER)["ac_power"]["value"] > 100
        assert work()["jobs"][-1]["charged_usd"] == 0
        replay_to(client, wall, 624)
        returned = work()["jobs"][-1]
        assert returned["charged_usd"] == 250 and returned["returned_at_farm"]
        assert detail()["stage"] == "awaiting_verification"
        ground = work()["jobs"][0]["evidence"]
        stale = substituted.model_copy(update={
            "id": ground["id"] + ":inverter-airflow", "source_id": component["id"],
            "farm_time": datetime.fromisoformat(returned["returned_at_farm"]),
        })
        forged = RecoveryCheck(id=stale.id + ":check", check="inverter-airflow", run_id=job["run_id"],
                               asset_id=INVERTER, farm_time=stale.farm_time, outcome="fail", evidence_id=stale.id)
        with pytest.raises(RecoveryConflict, match="committed repair reading"):
            app.state.recovery.ingest(job["run_id"], observations=(stale,), checks=(forged,), contract_id=contract["id"])
        assert observations(client, INVERTER)["temperature"]["value"] == observations(client, PEER)["temperature"]["value"]
        wall.seconds += 2400 - clock(client)["tick"]
        closed = eventually(detail, lambda item: item["stage"] == "resolved", seconds=35)
        record, = closed["recovery"]
        assert record["service"]["id"] == job["id"]
        assert record["verdict"]["window"]["status"] == "recovered"
        assert record["verdict"]["window"]["calculation"]["pi_after"] == pytest.approx(1, abs=.015)
        check, = record["verdict"]["window"]["checks"]
        assert check["evidence_id"] == f"{job['id']}:evidence:inverter-airflow"
        assert record["interpretation"]["verdict_id"] == record["verdict"]["id"]
        assert work()["incurred_case_usd"] == 310
        profile = client.get("/api/agents/platform_engineer/profile", params={"case_id": case["id"]}).raise_for_status().json()
        fact, = profile["memory"]["facts"]
        assert (fact["action"], fact["service_target_id"], fact["affected_footprint"], fact["cause_status"]) == (
            "inverter_cooling_service", INVERTER, [INVERTER], "inconclusive",
        )
        assert {record["verdict"]["id"], record["interpretation"]["verdict_id"], check["id"], check["evidence_id"],
                closed["decisions"][-1]["id"]} <= set(fact["evidence_ids"])
        eventually(lambda: clock(client), lambda item: not item.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 2600)
        recurrent, = [item for item in client.get("/api/cases").json()["cases"] if item["id"] != case["id"]]
        assert recurrent["recurrence_of"] == case["id"] and recurrent["run_id"] == case["run_id"]
        assert recurrent["budget_id"] == case["budget_id"]
        recurrence_work = client.get(f"/api/cases/{recurrent['id']}/inspections").json()
        assert recurrence_work["incurred_case_usd"] == 310
        assert recurrence_work["remaining_case_usd"] <= recurrent["physical_cap_usd"] - 310


def ground_visit(client, wall, onset=512):
    from datetime import datetime
    from tests.test_inspection_jobs import eventually

    replay_to(client, wall, onset)
    case, = client.get("/api/cases").json()["cases"]
    path = f"/api/cases/{case['id']}"
    detail = lambda: client.get(path).json()
    work = lambda: client.get(path + "/inspections").json()
    ground, = eventually(work, lambda item: len(item["jobs"]) == 1)["jobs"]
    state = eventually(lambda: clock(client), lambda item: not item.get("diagnostic_hold_task_id"))
    due = int((datetime.fromisoformat(ground["due_at_farm"]) - datetime.fromisoformat(state["farm_time"])).total_seconds() / 60)
    replay_to(client, wall, state["tick"] + due)
    return detail, work


def service_window(tmp_path, monkeypatch, fixture, action, *, criteria=None, transport=None):
    import httpx
    from backend.platform_config import PlatformLimits
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                     recovery_criteria=criteria, platform_limits=PlatformLimits(case_starts=18),
                     platform_transport=httpx.MockTransport(transport or controlled_policy(action)))
    return app, wall


def return_job(client, wall, work):
    from datetime import datetime
    from tests.test_inspection_jobs import eventually

    job = eventually(work, lambda item: len(item["jobs"]) == 2)["jobs"][-1]
    state = eventually(lambda: clock(client), lambda item: not item.get("diagnostic_hold_task_id"))
    remaining = int((datetime.fromisoformat(job["due_at_farm"]) - datetime.fromisoformat(state["farm_time"])).total_seconds() / 60)
    replay_to(client, wall, state["tick"] + remaining)
    return work()["jobs"][-1]


def test_reset_retrips_preserving_case_history_budget_and_failed_screen(tmp_path, monkeypatch):
    from backend.replay_fixture import inverter_trip_demo
    from tests.test_inspection_jobs import eventually
    from tests.test_replay import command

    app, wall = service_window(tmp_path, monkeypatch, inverter_trip_demo(power_noise=0, physical_case_cap_usd=300),
                               "inverter_reset")
    with TestClient(app) as client:
        detail, work = ground_visit(client, wall)
        reset = return_job(client, wall, work)
        assert reset["charged_usd"] == 50
        assert observations(client, INVERTER)["state"]["value"] == "Derating"
        assert observations(client, INVERTER)["ac_power"]["value"] > 0
        returned = clock(client)["tick"]
        replay_to(client, wall, returned + 8)
        assert observations(client, INVERTER)["alarm"]["value"] == "Overtemperature trip"
        assert observations(client, INVERTER)["ac_power"]["value"] == 0
        assert any("Trip recurred" in item["summary"] for item in detail()["evidence"])
        wall.seconds += 60
        settled = eventually(detail, lambda item: item["recovery"][0].get("interpretation"))
        case_id, budget = settled["id"], settled["budget_id"]
        assert settled["stage"] == "decision_ready"
        window = settled["recovery"][0]["verdict"]["window"]
        assert window["status"] == "not_recovered"
        check, = window["checks"]
        assert (check["check"], check["outcome"]) == ("inverter-return-screen", "fail")
        assert work()["remaining_case_usd"] == 190
        eventually(lambda: clock(client), lambda item: not item.get("diagnostic_hold_task_id"))
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 512)
        again, = client.get("/api/cases").json()["cases"]
        assert (again["budget_id"], again["recurrence_of"], again["recurrence_from_prior_replay"]) == (budget, case_id, True)
        assert again["id"] != case_id and again["physical_cap_usd"] == 300
        balance = client.get(f"/api/cases/{again['id']}/inspections").json()
        assert balance["incurred_case_usd"] == 110
        assert balance["remaining_case_usd"] <= 190


@pytest.mark.parametrize(("at_diagnosis", "at_return", "action", "cost"), (
    ("cooling_restriction", "component_defect", "inverter_cooling_service", 250),
    ("component_defect", "cooling_restriction", "inverter_component_repair", 900),
    ("component_defect", "component_defect", "inverter_component_repair", 900),
))
def test_scoped_service_charges_for_work_and_repairs_only_matching_condition(
    tmp_path, monkeypatch, at_diagnosis, at_return, action, cost,
):
    from backend.replay_fixture import InverterFault, inverter_trip_demo
    from backend.solar_day import END_TICK
    from tests.test_inspection_jobs import eventually

    # A changed on-site condition can make the otherwise justified, already
    # attending service ineffective. The new condition reports Normal.
    first = InverterFault(asset_id=INVERTER, start_tick=512, end_tick=565, condition=at_diagnosis)
    second = InverterFault(asset_id=INVERTER, start_tick=565, end_tick=END_TICK + 1, condition=at_return,
                           trip=False, report_normal=True)
    matched = at_diagnosis == at_return
    fixture = inverter_trip_demo(power_noise=0, inverter_faults=(
        (first.model_copy(update={"end_tick": END_TICK + 1}),) if matched else (first, second)
    ))
    app, wall = service_window(tmp_path, monkeypatch, fixture, action)
    with TestClient(app) as client:
        detail, work = ground_visit(client, wall)
        job = return_job(client, wall, work)
        assert job["charged_usd"] == cost and work()["incurred_case_usd"] == cost + 60
        target, peer = observations(client, INVERTER), observations(client, PEER)
        if matched:
            assert target["dc_power"]["value"] == peer["dc_power"]["value"]
            assert target["state"]["value"] == peer["state"]["value"]
        else:
            assert target["state"]["value"] == "Normal"
            assert target["dc_power"]["value"] < .7 * peer["dc_power"]["value"]
            assert target["ac_power"]["value"] < .7 * peer["ac_power"]["value"]
        wall.seconds += 2400 - clock(client)["tick"]
        settled = eventually(detail, lambda view: view["recovery"][0].get("interpretation"), seconds=20)
        record, = settled["recovery"]
        assert record["verdict"]["window"]["status"] == ("recovered" if matched else "not_recovered")
        if matched:
            eventually(detail, lambda view: view["stage"] == "resolved")
        else:
            assert settled["stage"] == "decision_ready"
            assert record["verdict"]["window"]["calculation"]["pi_after"] < .70


@pytest.mark.parametrize("restricted", ("curtailment", "clipping", "too_few"))
def test_uninformative_post_window_stays_inconclusive(tmp_path, monkeypatch, restricted):
    from backend.recovery_contracts import RecoveryCriteria
    from backend.replay_fixture import ExportWindow, inverter_trip_demo
    from backend.solar_day import END_TICK
    from tests.test_inspection_jobs import eventually

    options = {"export_limits": (ExportWindow(start_tick=620, end_tick=END_TICK, limit_kw=1800),)} if (
        restricted == "curtailment"
    ) else {}
    expiry = 12 if restricted == "too_few" else 230 if restricted == "clipping" else 90
    criteria = RecoveryCriteria(expiry_minutes=expiry)
    app, wall = service_window(tmp_path, monkeypatch, inverter_trip_demo(power_noise=0, **options),
                               "inverter_cooling_service", criteria=criteria)
    with TestClient(app) as client:
        detail, work = ground_visit(client, wall)
        job = return_job(client, wall, work)
        assert job["charged_usd"] == 250
        wall.seconds += expiry + 5
        settled = eventually(detail, lambda view: view["recovery"][0].get("interpretation"), seconds=16)
        record, = settled["recovery"]
        verdict = record["verdict"]
        assert verdict["trigger"] == "expired" and verdict["window"]["status"] == "inconclusive"
        assert settled["stage"] == "decision_ready"
        assert settled["milestones"]["verified_outcome_at"] == verdict["verified_at"]
        assert all(row["pi"] is None for row in verdict["window"]["post_evidence"]
                   if row["sample"]["clipped"] or row["sample"]["curtailed"])
        if restricted == "curtailment":
            assert any(row["sample"]["curtailed"] for row in verdict["window"]["post_evidence"])
        if restricted == "clipping":
            assert any(row["sample"]["clipped"] for row in verdict["window"]["post_evidence"])


def delayed_service_order(entered, release, returned):
    import asyncio
    import json

    from tests.test_inspection_jobs import intent
    from tests.test_platform_diagnosis import tool_response

    normal = controlled_policy()

    async def delayed_order(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER") and intent(body)["inspection_type"] == "inverter_cooling_service":
            entered.set()
            try:
                while not release.is_set():
                    await asyncio.sleep(.01)
            except asyncio.CancelledError:
                while not release.is_set():
                    await asyncio.sleep(.01)
            returned.set()
            return tool_response(18, "request_inspection", json.dumps(intent(body)))
        return await normal(request)

    return delayed_order


def test_parent_stop_fences_late_service_and_reset_inherits_hold(tmp_path, monkeypatch):
    from threading import Event

    from backend.replay_fixture import inverter_trip_demo
    from tests.test_replay import command

    entered, release, returned = Event(), Event(), Event()
    delayed_order = delayed_service_order(entered, release, returned)
    app, wall = service_window(tmp_path, monkeypatch, inverter_trip_demo(), "inverter_cooling_service",
                               transport=delayed_order)
    with TestClient(app) as client:
        detail, work = ground_visit(client, wall)
        try:
            assert entered.wait(7)
            assignment = work()["assignments"][-1]
            assert work()["reserved_case_usd"] == 250
            state = clock(client)
            stop = f"/api/cases/{detail()['id']}/inspections/{assignment['id']}/stop"
            assert client.post(stop, params={"demo_persona_id": "bob"}, json={
                "run_id": state["run_id"], "replay_version": state["version"],
            }).status_code == 204
        finally:
            release.set()
        assert returned.wait(5)
        replay_to(client, wall, 625)
        assert len(work()["jobs"]) == 1 and work()["incurred_case_usd"] == 60 and work()["reserved_case_usd"] == 0
        assert detail()["recovery"][0]["state"] == "registered"
        assert observations(client, INVERTER)["state"]["value"] == "Tripped"
        past = detail()
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 512)
        case, = client.get("/api/cases").json()["cases"]
        new = client.get(f"/api/cases/{case['id']}").json()
        assert new["budget_id"] == past["budget_id"] and new["recurrence_of"] == past["id"]
        assert any(hold["id"].endswith(":inspection-stop") and hold["released_at"] is None for hold in new["holds"])
        fresh = client.get(f"/api/cases/{case['id']}/inspections").json()
        assert fresh["remaining_case_usd"] == fresh["case_cap_usd"] - 60 and fresh["jobs"] == []


@pytest.mark.parametrize(("trip_tick", "curtailed"), ((625, True), (900, False)))
def test_committed_trip_during_settling_or_before_selected_pi_holds_recovery(tmp_path, monkeypatch, trip_tick, curtailed):
    from backend.replay_fixture import ExportWindow, InverterFault, inverter_trip_demo
    from tests.test_inspection_jobs import eventually

    window, = inverter_trip_demo().inverter_faults
    limits = (ExportWindow(start_tick=trip_tick, end_tick=trip_tick + 1, limit_kw=2500),) if curtailed else inverter_trip_demo().export_limits
    fixture = inverter_trip_demo(power_noise=0, export_limits=limits, inverter_faults=(
        window.model_copy(update={"end_tick": trip_tick}),
        InverterFault(asset_id=INVERTER, start_tick=trip_tick, end_tick=trip_tick + 1, condition="component_defect"),
    ))
    app, wall = service_window(tmp_path, monkeypatch, fixture, "inverter_cooling_service",
                               transport=controlled_policy(try_close=True))
    with TestClient(app) as client:
        detail, work = ground_visit(client, wall)
        job = return_job(client, wall, work)
        assert clock(client)["tick"] == 624 and job["charged_usd"] == 250
        wall.seconds += 942 - clock(client)["tick"]
        settled = eventually(detail, lambda view: view["recovery"][0].get("interpretation"), seconds=15)
        trip, = [row for row in settled["evidence"] if row["tick"] == trip_tick and row["rule"] == "alarm"]
        assert "Conversion protection trip" in trip["summary"]
        window = settled["recovery"][0]["verdict"]["window"]
        assert window["calculation"]["pi_after"] == pytest.approx(1)
        assert window["status"] == "inconclusive"
        assert any(trip["id"] in note for note in window["limitations"])
        decision = eventually(detail, lambda view: any(
            (task.get("last_outcome") or {}).get("code") == "closure_held" for task in view["tasks"]
        ))
        assert decision["stage"] != "resolved"
        refused = next(task["last_outcome"] for task in decision["tasks"]
                       if (task.get("last_outcome") or {}).get("code") == "closure_held")
        assert f"An unresolved inverter trip after return prevents closure ({trip['id']})." in refused["detail"]
        profile = client.get("/api/agents/platform_engineer/profile", params={"case_id": decision["id"]}).raise_for_status().json()
        assert profile["memory"]["facts"] == []


@pytest.mark.parametrize("gap", ("missing", "stale"))
@pytest.mark.parametrize("boundary", ("ground", "return"))
def test_inverter_service_preserves_ac_gaps_and_requires_an_aligned_diagnostic_basis(
    tmp_path, monkeypatch, gap, boundary,
):
    from backend.replay_fixture import InverterGap, inverter_trip_demo
    from tests.test_inspection_jobs import eventually

    tick = 533 if boundary == "ground" else 624
    fixture = inverter_trip_demo(power_noise=0, inverter_gaps=(
        InverterGap(asset_id=INVERTER, channel="ac_power", start_tick=tick, end_tick=tick + 1, quality=gap),
    ))
    app, wall = service_window(tmp_path, monkeypatch, fixture, "inverter_cooling_service")
    with TestClient(app) as client:
        detail, work = ground_visit(client, wall)
        if boundary == "ground":
            result = eventually(detail, lambda view: len(view["decisions"]) >= 2, seconds=10)
            assert result["decisions"][-1]["chosen"]["kind"] == "request_evidence"
            job, = work()["jobs"]
            assert job["charged_usd"] == 60 and not result["recovery"]
        else:
            job = return_job(client, wall, work)
            assert job["charged_usd"] == 250
        ac = next(row for row in job["evidence"]["conditions"] if row["channel"] == "Delivered AC power")
        actual = observations(client, INVERTER)["ac_power"]
        assert ac["value"] == actual["value"]
        assert ac["quality"] == "unavailable" and ac["source_quality"] == actual["quality"] == gap
        assert ac.get("observed_at_farm") == actual.get("observed_at_farm")
        assert len(job["evidence"]["readings"]) >= 2
        if boundary == "return":
            wall.seconds += 942 - clock(client)["tick"]
            closed = eventually(detail, lambda view: view["stage"] == "resolved", seconds=15)
            assert closed["recovery"][0]["verdict"]["window"]["status"] == "recovered"
