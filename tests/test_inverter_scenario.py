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


def controlled_policy(action="inverter_cooling_service"):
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
                    body, "close" if verification["verdict"] == "recovered" else "request_evidence",
                    evidence_ids=verification["evidence_ids"][:1],
                ))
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
                if len(outputs) == 2:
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
            return tool_response(11, "check_data_quality")
        result = assessment(data["evidence_id"])
        result["findings"] = "A single inverter is deficient. Check its scoped panel test and aligned operating point."
        return answer_response(12, result)
    return proxy


def test_matching_cooling_service_uses_ground_readings_exact_quote_and_independent_verification(tmp_path, monkeypatch):
    import httpx
    import pytest

    from backend.replay_fixture import inverter_trip_demo
    from tests.test_inspection_jobs import eventually
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=inverter_trip_demo(power_noise=0),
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
