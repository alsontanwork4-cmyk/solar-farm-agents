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


def controlled_policy(*, service="connector_repair", pixels=None):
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
                                       "iv_readings", "surface_deposit_like", "uncertain") if key in allowed)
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
        assert record["verdict"]["window"]["checks"][0]["check"] == "connection-seating"
        assert record["verdict"]["window"]["calculation"]["restored_fraction"] == pytest.approx(1, abs=.015)
        assert record["interpretation"]["finding"] is not None
        order = next(task for task in closed["tasks"] if task["causation_id"] == job["assignment_id"])
        assert {call["evidence_id"] for call in order["runtime_observed"]["tools"]} == {job["id"]}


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


import pytest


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
    cost = 80 + 140 + 280 if chosen == "module_replace" else cost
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
