import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from tests.test_replay import WallClock, clock, command, observations, wait_for_tick


MPPT = "B02-I01-M04"
CIRCUIT = f"{MPPT}-S01"


def test_authored_input_loss_opens_only_at_the_installed_mppt(tmp_path, monkeypatch):
    monkeypatch.setenv("SOLAR_DEMO_SCENARIO", "string-fault")
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, platform_enabled=False)) as client:
        ready = clock(client)
        assert ready["scenario_id"] == "string-fault"
        assert command(client, "start", ready).status_code == 200
        wall.seconds = 5
        wait_for_tick(client, 515)
        case, = client.get("/api/cases").json()["cases"]
        assert case["asset_id"] == MPPT
        assert case["category"] == "equipment"
        assert set(observations(client, MPPT)) == {"mppt_voltage", "mppt_current"}
        string = observations(client, CIRCUIT)
        assert string["string_current"]["quality"] == "not_instrumented"
        assert string["string_current"]["value"] is None
        assert string["mppt_current"]["asset_id"] == MPPT
        detail = client.get(f"/api/cases/{case['id']}").json()
        assert detail["tasks"][0]["recipient"] == "platform_engineer"
        assert "connector" not in str(detail).lower()


def test_typed_services_keep_exact_demo_quotes_and_isolation():
    from backend.inspection_jobs_catalog import CATALOG

    connector = CATALOG["connector_repair"]
    module = CATALOG["module_replace"]
    assert (connector.farm_minutes, connector.cost_usd, connector.resource, connector.isolation) == (60, 180, "crew", True)
    assert (module.farm_minutes, module.cost_usd, module.resource, module.isolation) == (90, 280, "crew", True)


def controlled_policy(*, service="connector_repair", pixels=None, measure_insulation=False):
    import base64
    import json

    from tests.test_inspection_jobs import function_output, intent
    from tests.test_manager_decisions import decision_reply
    from tests.test_platform_diagnosis import answer_response, assessment, tool_response
    from tests.test_soiling_loop import output_json

    async def proxy(request):
        body = json.loads(request.content)
        instructions = body["instructions"]
        data = output_json(body)
        outputs = [item for item in body["input"] if item.get("type") == "function_call_output"]
        assert all(term not in str(body["input"]) for term in ("current_fraction", "visible_connections", "string_windows"))
        if instructions.startswith("FARM MANAGER DECISION"):
            if not data:
                return tool_response(1, "compare_action_options")
            state = json.loads(body["input"][0]["content"])
            if verification := state.get("verification"):
                return answer_response(2, decision_reply(
                    body, "close" if verification["verdict"] == "recovered" else "request_evidence",
                    evidence_ids=verification["evidence_ids"][:1],
                ))
            done = {row["test"] for row in state.get("circuit_tests", [])}
            if contract := state.get("recovery_contract"):
                action, target = service, contract.get("service_target", {}).get("target_id", MPPT)
            elif not done and service == "cleaning_test_section":
                action, target = "ground_visual", MPPT
            elif not done:
                action, target = "string_current_clamp", MPPT
            elif service == "module_replace" and "iv_curve_test" not in done:
                action, target = "iv_curve_test", CIRCUIT
            elif measure_insulation and "insulation_test" not in done:
                action, target = "insulation_test", CIRCUIT
            elif "ground_visual" not in done:
                action, target = "ground_visual", CIRCUIT
            else:
                return answer_response(2, decision_reply(body, "request_evidence"))
            estimate = data["data"]
            option = next((row for row in estimate["options"] if row["id"] == f"{action}:{target}"), None)
            assert option and option["implemented"] and not option.get("unavailable_reason"), option
            grant = {
                "target_id": target, "quantity": 1, "quote_version": option["quote_version"],
                "cost_cap_usd": option["quote_usd"], "expires_in_farm_minutes": 100,
                "case_revision": estimate["case_revision"], "recovery_contract_id": option.get("recovery_contract_id"),
            }
            return answer_response(2, decision_reply(body, option["id"], authorization=grant))
        if instructions.startswith("INSPECTION ORDER"):
            order = intent(body)
            if data is None:
                return tool_response(3, "request_inspection", json.dumps(order))
            if len(outputs) == 1 and order["inspection_type"] == service:
                return tool_response(4, "request_inspection", json.dumps(order))
            if len(outputs) == 2:
                assert output_json({"input": [outputs[0]]})["data"]["job_id"] == data["data"]["job_id"]
            return answer_response(5, {"job_id": data["data"]["job_id"]})
        if instructions.startswith(("INSPECTION INTERPRETATION", "INSPECTION SYNTHESIS")):
            if data is None:
                return tool_response(6, "read_inspection_evidence")
            original = output_json({"input": [outputs[0]]})
            allowed = original["data"]["allowed_claim_assets"]
            if pixels is not None and isinstance(frames := function_output({"input": [outputs[0]]}), list):
                pixels.extend(base64.b64decode(item["image_url"].split(",", 1)[1])
                              for item in frames if item["type"] == "input_image")
            kind = next(key for key in ("connector_seating", "current_difference", "module_test_readings",
                                       "iv_readings", "insulation_readings", "surface_deposit_like", "uncertain") if key in allowed)
            if instructions.startswith("INSPECTION SYNTHESIS") and any(
                tool["name"] == "get_recovery_inputs" for tool in body["tools"]
            ):
                if len(outputs) == 1:
                    return tool_response(7, "get_recovery_inputs")
                if len(outputs) == 2 and data["data"]["drafts"]:
                    draft = next(row for row in data["data"]["drafts"] if row["measurement"] == "dc_pi")
                    return tool_response(8, "register_recovery_contract", json.dumps(draft))
                if len(outputs) == 3:
                    assert data["status"] == "ok", data
            return answer_response(9, {
                "evidence_id": original["evidence_id"],
                "disposition": "inconclusive" if kind == "uncertain" else "scoped_observation",
                "claims": [{"kind": kind, "asset_ids": allowed[kind] or original["data"]["evidence"]["covered_asset_ids"]}],
            })
        if instructions.startswith("Act as Platform Engineer. Interpret"):
            state = json.loads(body["input"][0]["content"].split("\n", 1)[1])["verification"]
            return answer_response(10, {
                "contract_id": state["contract_id"], "verdict_id": state["verdict_id"],
                "calculation_id": state["calculation"]["id"], "finding": state["allowed_finding"],
                "evidence_ids": [state["verdict_id"]], "next_test": next(iter(state["allowed_next_tests"]), None),
            })
        if data is None:
            return tool_response(11, "compare_peers")
        result = assessment(data["evidence_id"])
        result["findings"] = "An aggregate input deficit persists at the common inverter operating point. Clamp both strings."
        return answer_response(12, result)
    return proxy


def test_connector_repair_uses_ambiguous_pixels_and_exact_affected_scope(tmp_path, monkeypatch):
    from datetime import datetime, timedelta

    import httpx
    import pytest

    from backend.platform_config import PlatformLimits
    from backend.replay_fixture import string_fault_demo
    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import eventually
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    wall = WallClock()
    pixels = []
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=string_fault_demo(power_noise=0),
                     platform_transport=httpx.MockTransport(controlled_policy(pixels=pixels)), manager_enabled=True,
                     platform_limits=PlatformLimits(case_starts=20))
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        case, = client.get("/api/cases").json()["cases"]
        path = f"/api/cases/{case['id']}"
        detail = lambda: client.get(path).json()
        work = lambda: client.get(path + "/inspections").json()
        for count, minute in ((1, 545), (2, 566)):
            eventually(work, lambda item: len(item["jobs"]) == count)
            eventually(lambda: clock(client), lambda item: not item.get("diagnostic_hold_task_id"))
            replay_to(client, wall, minute)
        job = eventually(work, lambda item: len(item["jobs"]) == 3, seconds=10)["jobs"][-1]
        assert job["quote"]["inspection_type"] == "connector_repair" and job["target_id"] == CIRCUIT
        planned = next(row for row in detail()["decisions"] if row["assignment_id"] == job["assignment_id"])
        estimate = next(row for row in planned["estimate"]["comparison"]["options"] if row["id"] == planned["option_id"])
        assert 0 < estimate["downtime_export_kwh"] < 15.6
        contract, = detail()["recovery"]
        assert contract["contract"]["draft"]["asset_id"] == MPPT
        assert contract["contract"]["pi_before"] == pytest.approx(.775, abs=.001)
        capture = work()["jobs"][1]["evidence"]["capture"]
        assert capture["quality"] == "inconclusive" and capture["delta_t_c"] is None
        asset = f"/api/inspection-media/captures/{capture['capture_id']}/frames/{capture['views']['rgb_wide']}"
        assert pixels == [client.get(asset).content]
        eventually(lambda: clock(client), lambda item: not item.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 567)
        assert work()["jobs"][-1]["status"] == "attending"
        assert observations(client, MPPT)["mppt_current"]["value"] / observations(client, "B02-I01-M05")["mppt_current"]["value"] == pytest.approx(.5)
        assert command(client, "pause", clock(client)).status_code == 200
        assert work()["jobs"][-1]["charged_usd"] == 0
        assert command(client, "resume", clock(client)).status_code == 200
        wall.seconds += 1100 - clock(client)["tick"]
        closed = eventually(detail, lambda item: item["stage"] == "resolved", seconds=20)
        record, = closed["recovery"]
        current_job = work()["jobs"][-1]
        assert current_job["charged_usd"] == 180 and work()["incurred_case_usd"] == 320
        assert datetime.fromisoformat(current_job["completed_at_farm"]) - datetime.fromisoformat(current_job["attended_at_farm"]) == timedelta(minutes=60)
        assert record["verdict"]["window"]["status"] == "recovered"
        returned_check, = record["verdict"]["window"]["checks"]
        assert returned_check["check"] == "connection-seating"
        assert returned_check["farm_time"] == current_job["returned_at_farm"]
        assert record["verdict"]["window"]["calculation"]["restored_fraction"] == pytest.approx(1, abs=.015)
        assert record["interpretation"]["finding"] is not None
        order = next(task for task in closed["tasks"] if task["causation_id"] == job["assignment_id"])
        assert {call["evidence_id"] for call in order["runtime_observed"]["tools"]} == {job["id"]}
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        replayed, = client.get("/api/cases").json()["cases"]
        assert replayed["budget_id"] == closed["budget_id"] and replayed["id"] != closed["id"]
        reset_work = client.get(f"/api/cases/{replayed['id']}/inspections").json()
        assert reset_work["incurred_case_usd"] == 320
        assert all(row["quote"]["inspection_type"] != "connector_repair" for row in reset_work["jobs"])


def run_plan(client, wall, expected_actions, *, detection=514):
    from datetime import datetime, timedelta

    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import eventually

    replay_to(client, wall, detection)
    case, = client.get("/api/cases").json()["cases"]
    path = f"/api/cases/{case['id']}"
    detail = lambda: client.get(path).json()
    work = lambda: client.get(path + "/inspections").json()
    for number, action in enumerate(expected_actions, 1):
        job = eventually(work, lambda view: len(view["jobs"]) == number, seconds=10)["jobs"][-1]
        assert job["quote"]["inspection_type"] == action
        state = eventually(lambda: clock(client), lambda view: not view.get("diagnostic_hold_task_id"))
        minutes = (datetime.fromisoformat(job["due_at_farm"]) - datetime.fromisoformat(state["farm_time"])) // timedelta(minutes=1)
        replay_to(client, wall, state["tick"] + minutes)
    return detail, work


@pytest.mark.parametrize(("chosen", "fault", "verdict", "cost"), [
    ("module_replace", "matched", "recovered", 500),
    ("module_replace", "wrong_target", "not_recovered", 500),
    ("connector_repair", "wrong_type", "not_recovered", 320),
    ("cleaning_test_section", "cleaning", "not_recovered", 180),
])
def test_authorized_service_does_not_clear_a_different_fault(tmp_path, monkeypatch, chosen, fault, verdict, cost):
    import httpx

    from backend.platform_config import PlatformLimits
    from backend.replay_fixture import ElectricalDefect, string_fault_demo
    from tests.test_inspection_jobs import eventually
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    wall = WallClock()
    authored = string_fault_demo(power_noise=0)
    window, = authored.string_windows
    module = f"{CIRCUIT}-P07"
    if fault == "cleaning":
        window = window.model_copy(update={"reflected_fraction": 0, "transmission": .975})
    else:
        failing = module if fault != "wrong_target" else f"{CIRCUIT}-P08"
        defects = [ElectricalDefect(kind="module", target_id=failing, current_fraction=.55)]
        if fault == "wrong_type":
            # The closer inspection really sees a displaced collar, but it
            # does not explain the current deficit in this control.
            defects.append(ElectricalDefect(kind="connector", target_id=CIRCUIT, current_fraction=1, collar_gap_mm=2.4))
        if fault == "wrong_target":
            defects.append(ElectricalDefect(kind="module", target_id=module, current_fraction=1, module_test_fraction=.79))
        window = window.model_copy(update={"defects": tuple(defects)})
    fixture = string_fault_demo(power_noise=0, string_windows=(window,),
                                module_resolved_tests=(module,) if chosen == "module_replace" else (),
                                visible_connections=(CIRCUIT,) if chosen == "connector_repair" else ())
    if chosen == "module_replace":
        # Production monitoring sees only the string imbalance. The exact
        # accessible module enters through the isolated test.
        actions = ("string_current_clamp", "iv_curve_test", "module_replace")
    elif chosen == "cleaning_test_section":
        actions = ("ground_visual", "cleaning_test_section")
    else:
        actions = ("string_current_clamp", "ground_visual", "connector_repair")
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                     platform_limits=PlatformLimits(case_starts=20),
                     platform_transport=httpx.MockTransport(controlled_policy(service=chosen)))
    with TestClient(app) as client:
        detail, work = run_plan(client, wall, actions)
        service = work()["jobs"][-1]
        assert service["status"] == "completed"
        assert work()["incurred_case_usd"] == cost and work()["reserved_case_usd"] == 0
        assert (service["service_comparison"]["physical_dc_delta_kw"] > 1) == (fault == "matched")
        if chosen == "module_replace":
            assert service["target_id"] == module and service["quote"]["farm_minutes"] == 90
            assert service["quote"]["isolation"]
        wall.seconds += 1120 - clock(client)["tick"]
        state = eventually(detail, lambda item: len(item["decisions"]) == len(actions) + 1, seconds=22)
        assert state["recovery"][-1]["verdict"]["window"]["status"] == verdict
        assert (state["stage"] == "resolved") == (verdict == "recovered")
        assert state["decisions"][-1]["chosen"]["kind"] == ("close" if verdict == "recovered" else "request_evidence")


def test_ambiguous_overview_and_aggregate_iv_do_not_authorize_a_component(tmp_path, monkeypatch):
    import httpx

    from backend.platform_config import PlatformLimits
    from backend.replay_fixture import string_fault_demo
    from tests.test_inspection_jobs import demo_request, eventually
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = string_fault_demo(visible_connections=())
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                     platform_limits=PlatformLimits(case_starts=22),
                     platform_transport=httpx.MockTransport(controlled_policy(service="module_replace")))
    with TestClient(app) as client:
        detail, work = run_plan(client, wall, ("string_current_clamp", "iv_curve_test", "ground_visual"))
        state = eventually(detail, lambda item: len(item["decisions"]) == 4, seconds=10)
        assert state["decisions"][-1]["chosen"]["kind"] == "request_evidence"
        assert state["recovery"] == []
        iv, visual = work()["jobs"][1:]
        assert iv["evidence"]["covered_asset_ids"] == [CIRCUIT]
        assert any(reading["channel"] == "Peak sweep power" for reading in iv["evidence"]["readings"])
        assert visual["evidence"]["capture"]["quality"] == "inconclusive" and visual["evidence"]["readings"] == []
        base = f"/api/cases/{state['id']}/inspections"
        for repair, target in (("connector_repair", CIRCUIT), ("module_replace", f"{CIRCUIT}-P07")):
            refused = client.post(base + "/demo-assignments", json=demo_request(client, state, repair, target))
            assert refused.status_code == 409
        assert work()["incurred_case_usd"] == 280 and len(work()["assignments"]) == 3


def test_insulation_scope_and_peer_dc_verify_repair_while_ac_clips(tmp_path, monkeypatch):
    import httpx

    from backend.platform_config import PlatformLimits
    from backend.recovery_contracts import RecoveryCriteria
    from backend.replay_fixture import string_fault_demo
    from tests.test_inspection_jobs import eventually
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    wall = WallClock()
    window, = string_fault_demo().string_windows
    defect, = window.defects
    late = window.model_copy(update={"start_tick": 549, "insulation_mohm": 125,
                                     "defects": (defect.model_copy(update={"current_fraction": .79}),)})
    fixture = string_fault_demo(string_windows=(late,), export_limits=(), power_noise=0)
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                     platform_limits=PlatformLimits(case_starts=22), recovery_criteria=RecoveryCriteria(maximum_poa_difference=350),
                     platform_transport=httpx.MockTransport(controlled_policy(measure_insulation=True)))
    with TestClient(app) as client:
        detail, work = run_plan(
            client, wall, ("string_current_clamp", "insulation_test", "ground_visual", "connector_repair"), detection=551,
        )
        test = work()["jobs"][1]
        assert (test["target_id"], test["quote"]["farm_minutes"], test["charged_usd"]) == (CIRCUIT, 60, 180)
        assert test["evidence"]["covered_asset_ids"] == [CIRCUIT]
        resistance = next(reading for reading in test["evidence"]["readings"] if reading["unit"] == "MΩ")
        assert resistance["value"] == pytest.approx(125, rel=.03)
        assert "does not exclude" in test["evidence"]["limitations"][0]
        inverter = observations(client, "B02-I01")
        assert inverter["state"]["value"] == "Clipping"
        assert inverter["ac_power"]["value"] == 250
        comparison = work()["jobs"][-1]["service_comparison"]
        assert comparison["physical_dc_delta_kw"] > 2
        assert 0 <= comparison["delivered_export_delta_kw"] < .5
        wall.seconds += 70
        resolved = eventually(detail, lambda case: case["stage"] == "resolved", seconds=10)
        record, = resolved["recovery"]
        assert record["contract"]["draft"]["measurement"] == "dc_pi"
        assert record["contract"]["draft"]["asset_id"] == MPPT
        window = record["verdict"]["window"]
        assert window["status"] == "recovered"
        assert len([row for row in window["post_evidence"] if row["pi"] is not None and row["sample"]["clipped"]]) >= 15
        assert any(check["outcome"] == "pass" for check in window["checks"])


def test_two_percent_gain_is_inconclusive_even_with_passing_component_check():
    from datetime import timedelta

    from backend.recovery_contracts import RecoveryCheck, RecoveryComponentProtocol, RecoveryServiceTarget
    from backend.recovery_numerics import SupportedCheck, assess_window, freeze_contract
    from tests.test_recovery_numerics import AT, RUN, draft, samples, source

    history = source("history", "healthy_history", MPPT, measurement="dc_pi")
    faulted = source("faulted", "faulted_baseline", MPPT, measurement="dc_pi")
    post = source("post", "follow_up", MPPT, measurement="dc_pi")
    component = source("seating", "component_test", MPPT, measurement="dc_pi",
                       component_protocol=RecoveryComponentProtocol(check="seating-gap", unit="mm", lower=0, upper=.5))
    proposal = draft(asset_id=MPPT, measurement="dc_pi", required_checks=("seating-gap",), component_source_ids=("seating",),
                     service_target=RecoveryServiceTarget(action="connector_repair", target_id=CIRCUIT, evidence_ids=("measured",)))
    contract = freeze_contract(
        "case-small-input", RUN, 1, AT, proposal, (history, faulted, post, component),
        samples(history, [.99, 1.01] * 6, AT - timedelta(hours=2)) + samples(faulted, [.979] * 10, AT - timedelta(minutes=15)),
    )
    start = AT + timedelta(minutes=5)
    receipt = SupportedCheck(RecoveryCheck(
        id="seating-check", check="seating-gap", run_id=RUN, asset_id=MPPT, farm_time=start,
        outcome="pass", evidence_id="seating-observation",
    ))
    window = assess_window(contract, AT, samples(post, [.999] * 15, start), (receipt,), serviced_asset=CIRCUIT)
    assert window.calculation.gain == pytest.approx(.02)
    assert window.calculation.minimum_gain == pytest.approx(.03)
    assert window.status == "inconclusive"


def test_stopping_an_unbooked_repair_fences_the_late_order(tmp_path, monkeypatch):
    import asyncio
    import json
    from threading import Event

    import httpx

    from backend.platform_config import PlatformLimits
    from backend.replay_fixture import string_fault_demo
    from tests.test_case_queue import replay_to
    from tests.test_platform_diagnosis import scope_proxy, tool_response
    from tests.test_inspection_jobs import intent

    scope_proxy(monkeypatch)
    entered, release, returned = Event(), Event(), Event()
    wall = WallClock()
    normal = controlled_policy()

    async def delayed_order(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER") and intent(body)["inspection_type"] == "connector_repair":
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

    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=string_fault_demo(), manager_enabled=True,
                     platform_limits=PlatformLimits(case_starts=22), platform_transport=httpx.MockTransport(delayed_order))
    with TestClient(app) as client:
        detail, work = run_plan(client, wall, ("string_current_clamp", "ground_visual"))
        try:
            assert entered.wait(7)
            assignment = work()["assignments"][-1]
            assert assignment["allowed_types"] == ["connector_repair"] and work()["reserved_case_usd"] == 180
            state = clock(client)
            request = {"run_id": state["run_id"], "replay_version": state["version"]}
            stop = f"/api/cases/{detail()['id']}/inspections/{assignment['id']}/stop"
            assert client.post(stop, params={"demo_persona_id": "bob"}, json=request).status_code == 204
        finally:
            release.set()
        assert returned.wait(5)
        replay_to(client, wall, 650)
        assert len(work()["jobs"]) == 2 and work()["incurred_case_usd"] == 140 and work()["reserved_case_usd"] == 0
        assert detail()["recovery"][-1]["state"] == "registered"
        assert next(task for task in detail()["tasks"] if task["id"] == assignment["id"] + ":inspection_order")["state"] == "cancelled"
