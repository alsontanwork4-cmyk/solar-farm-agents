import base64
import json
from datetime import datetime, timedelta
from hashlib import sha256

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.replay_fixture import soiling_demo
from backend.storage import connect
from tests.test_case_queue import replay_to
from tests.test_field_ops import response_events
from tests.test_inspection_jobs import eventually, function_output, intent, workflow_proxy
from tests.test_manager_decisions import decision_reply, field_reply
from tests.test_platform_diagnosis import answer_response, scope_proxy, tool_response
from tests.test_replay import WallClock, clock, command, observations


def report(evidence):
    return {"evidence_id": evidence["evidence_id"], "disposition": "scoped_observation",
            "claims": [{"kind": "surface_deposit_like", "asset_ids": evidence["data"]["evidence"]["covered_asset_ids"]}]}


def output_json(body):
    output = function_output(body)
    return json.loads(output[0]["text"] if isinstance(output, list) else output) if output else None


def soiling_proxy(pixels, *, action="cleaning_block", verdict="recovered", omit_contract=False, wrong_scope=False, close_extra_citation=False, repeat_planning_reads=False):
    async def respond(request):
        body = json.loads(request.content)
        assert all(key not in str(body["input"]) for key in ("cleaning_effect", "string_windows", "output_fraction"))
        instructions = body["instructions"]
        output = output_json(body)
        if instructions.startswith("FARM MANAGER DECISION"):
            checkpoint = json.loads(body["input"][0]["content"])
            if output is None:
                if repeat_planning_reads and "inspection_synthesis" in checkpoint:
                    operations = [("compare_action_options", 0), ("get_inspection_catalog", 0),
                                  ("get_inspection_catalog", 1), ("compare_action_options", 0)]
                    return response_events(30, [{
                        "type": "function_call", "id": f"fc_repeat_{i}", "call_id": f"call_repeat_{i}",
                        "name": operation, "status": "completed", "arguments": json.dumps({"page": page}),
                    } for i, (operation, page) in enumerate(operations)])
                return tool_response(30, "compare_action_options")
            if "verification" in checkpoint:
                receipt = checkpoint["verification"]
                if verdict is not None:
                    assert receipt["verdict"] == verdict
                if receipt["verdict"] != "recovered" or action == "cleaning_test_section":
                    return answer_response(31, decision_reply(body, "request_evidence"))
                evidence_ids = receipt["evidence_ids"][:3]
                corrected = any(str(item.get("content", "")).startswith("Correct the decision once.") for item in body["input"])
                if close_extra_citation and not corrected:
                    evidence_ids = [*evidence_ids, checkpoint["evidence_ids"][0]]
                return answer_response(31, decision_reply(body, "close", evidence_ids=evidence_ids,
                                                          rationale="The exact block passed its committed recovery gate."))
            if "inspection_synthesis" in checkpoint:
                results = [item for item in body["input"] if item.get("type") == "function_call_output"]
                if repeat_planning_reads:
                    assert not body.get("tools"), "The exact scoped comparison should be followed by a decision turn."
                    body = {**body, "input": [results[0]]}
                contract = checkpoint.get("recovery_contract", {}).get("id")
                return answer_response(31, field_reply(body, action, expires_in_farm_minutes=270,
                                                       recovery_contract_id=contract))
            return answer_response(31, field_reply(body, "drone_rgb"))
        if instructions.startswith("INSPECTION ORDER") and 'cleaning_' in body["input"][0]["content"]:
            if output is None:
                attempted = {"inspection_type": "cleaning_block", "target_id": "B02"} if wrong_scope else {}
                return tool_response(27, "request_inspection", json.dumps(intent(body, **attempted)))
            calls = [item for item in body["input"] if item.get("type") == "function_call_output"]
            if wrong_scope:
                assert output["code"] == "out_of_scope"
                return answer_response(29, {"job_id": "refused"})
            if len(calls) == 1:
                assert output["status"] == "ok", output
                return tool_response(28, "request_inspection", json.dumps(intent(body)))
            assert json.loads(calls[0]["output"])["data"]["job_id"] == output["data"]["job_id"]
            return answer_response(29, {"job_id": output["data"]["job_id"]})
        if instructions.startswith("INSPECTION INTERPRETATION"):
            if output is None:
                return tool_response(21, "read_inspection_evidence")
            data = function_output(body)
            pixels.extend(base64.b64decode(item["image_url"].split(",", 1)[1])
                          for item in data if item["type"] == "input_image")
            return answer_response(22, report(output))
        if instructions.startswith("INSPECTION SYNTHESIS"):
            if output is None:
                return tool_response(23, "read_inspection_evidence")
            outputs = [item for item in body["input"] if item.get("type") == "function_call_output"]
            field = json.loads(outputs[0]["output"])
            if omit_contract:
                return answer_response(26, report(field))
            if len(outputs) == 1:
                return tool_response(24, "get_recovery_inputs")
            if len(outputs) == 2:
                kind = "ac_pi" if action == "cleaning_block" else "dc_pi"
                draft = next(row for row in output["data"]["drafts"] if row["measurement"] == kind)
                return tool_response(25, "register_recovery_contract", json.dumps(draft))
            assert output["status"] == "ok", output
            return answer_response(26, report(field))
        if instructions.startswith("Act as Platform Engineer. Interpret"):
            first = body["input"][0]["content"]
            checkpoint = json.loads(first.split("\n", 1)[1])["verification"]
            return answer_response(40, {
                "contract_id": checkpoint["contract_id"], "verdict_id": checkpoint["verdict_id"],
                "calculation_id": checkpoint["calculation"]["id"], "finding": checkpoint["allowed_finding"],
                "evidence_ids": [checkpoint["verdict_id"]], "next_test": next(iter(checkpoint["allowed_next_tests"]), None),
            })
        return await workflow_proxy(request)
    return respond


@pytest.mark.parametrize(("action", "effect", "status", "footprint", "quote", "minutes", "supported"), [
    ("cleaning_block", "complete", "recovered", "B02", 1000, 240, False),
    ("cleaning_block", "complete", "recovered", "B02", 1000, 240, True),
    ("cleaning_block", "partial", "not_recovered", "B02", 1000, 240, False),
    ("cleaning_block", "ineffective", "not_recovered", "B02", 1000, 240, False),
    ("cleaning_test_section", "complete", "recovered", "B02-I01-M04", 120, 45, False),
])
def test_cleaning_flows_through_roles_and_verification(tmp_path, monkeypatch, action, effect, status, footprint, quote, minutes,
                                                      supported):
    from tests.test_operations import MESSAGES, answer, decode_prompt, send as send_group, settled as settled_chat
    from tests.test_peer_consultation import consult, finding
    from tests.test_platform_diagnosis import assessment

    scope_proxy(monkeypatch)
    wall = WallClock()
    pixels = []
    database = tmp_path / "farm.sqlite3"
    prompts, history = [], []
    provider = soiling_proxy(pixels, action=action, verdict=status,
                             close_extra_citation=action == "cleaning_block" and status == "recovered")

    async def platform_proxy(request):
        body = json.loads(request.content)
        if supported and body["instructions"].startswith("# Platform Engineer") and (
            output := output_json(body)
        ):
            result = assessment(output["evidence_id"])
            result["hypotheses"][0]["state"] = "supported"
            return answer_response(12, result)
        return await provider(request)

    async def operations_proxy(request):
        body = json.loads(request.content)
        prompts.append(body)
        number = len(prompts)
        if "Read-only specialist consultation." in body["instructions"]:
            return finding(number)
        request_text = decode_prompt(body)["Current attributed request and protected context"]["request"]["text"]
        if request_text == "Ask Platform to assess this asset.":
            return (consult(number) if output_json(body) is None else answer(number, "Platform provided a scoped result."))
        if (output := output_json(body)) is None:
            assert all("write_memory" != tool["name"] for tool in body["tools"])
            return tool_response(number, "search_history", '{"query":"B02"}')
        history.append(output["data"])
        return answer(number, "Controlled result about comparable B02 outcomes.")

    app = create_app(database, monotonic=wall,
                     replay_fixture=soiling_demo(cleaning_effect=effect, power_noise=0),
                     platform_transport=httpx.MockTransport(platform_proxy),
                     operations_transport=httpx.MockTransport(operations_proxy),
                     manager_enabled=True)
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        case, = client.get("/api/cases").json()["cases"]
        assert case["asset_id"] == "B02"
        base = f"/api/cases/{case['id']}"
        detail = lambda: client.get(base).json()
        work = lambda: client.get(base + "/inspections").json()
        eventually(work, lambda view: len(view["jobs"]) == 1)
        eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 540)
        eventually(work, lambda view: len(view["jobs"]) == 2, seconds=12)
        eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        inspection, cleaning = work()["jobs"]
        assert inspection["status"] == "completed"
        assert (cleaning["quote"]["inspection_type"], cleaning["target_id"], cleaning["reserved_usd"]) == (action, footprint, quote)
        before = inspection["evidence"]["capture"]
        url = f"/api/inspection-media/captures/{before['capture_id']}/frames/{before['views']['rgb_wide']}"
        assert len(pixels) == 1 and sha256(pixels[0]).digest() == sha256(client.get(url).content).digest()
        contract = detail()["recovery"][0]["contract"]
        assert cleaning["recovery_contract_id"] == contract["id"]
        assert contract["draft"]["asset_id"] == footprint
        assert contract["pi_before"] < contract["pi_ref"] - .08
        assert cleaning["quote"]["farm_minutes"] == minutes
        assert (work()["case_cap_usd"], work()["replay_cap_usd"]) == (2000, 10000)
        assert (work()["incurred_case_usd"], work()["reserved_case_usd"]) == (80, quote)
        replay_time = datetime.fromisoformat(clock(client)["farm_time"])
        due = clock(client)["tick"] + (datetime.fromisoformat(cleaning["due_at_farm"]) - replay_time) // timedelta(minutes=1)
        replay_to(client, wall, due - 1)
        assert detail()["stage"] == "work_in_progress"
        assert work()["jobs"][1]["service_comparison"] is None
        def input_current(asset):
            return observations(client, asset)["mppt_current"]["value"]

        if action == "cleaning_test_section":
            assert input_current(footprint) / input_current("B02-I01-M05") == pytest.approx(1.1723, abs=.0001)
        replay_to(client, wall, due)
        if action == "cleaning_test_section":
            assert input_current(footprint) / input_current("B02-I01-M05") == pytest.approx(1.3446, abs=.0001)
        waiting = detail()
        assert waiting["stage"] == "awaiting_verification"
        assert [step["recipient"] for step in waiting["tasks"] if step["state"] == "waiting"] == ["platform_engineer"]
        assert waiting["recovery"][0]["service"]["id"] == cleaning["id"]
        after = work()["jobs"][1]
        assert after["charged_usd"] == quote
        assert after["evidence"]["comparison_capture_id"] == before["capture_id"]
        assert after["evidence"]["capture"]["asset_ids"] == before["asset_ids"]
        assert after["evidence"]["capture"]["captured_at_farm"] == after["returned_at_farm"]
        assert work()["reserved_case_usd"] == 0
        comparison = after["service_comparison"]
        assert comparison["footprint_id"] == footprint
        if effect == "ineffective":
            assert comparison["physical_dc_delta_kw"] == comparison["delivered_export_delta_kw"] == 0
        else:
            assert comparison["physical_dc_delta_kw"] > 0
        wall.seconds += 1050 - clock(client)["tick"]
        resolved = eventually(detail, lambda case: len(case["decisions"]) == 3 or any(
            (task.get("last_outcome") or {}).get("code") == "closure_held" for task in case["tasks"]
        ), seconds=15)
        full_recovery = action == "cleaning_block" and status == "recovered"
        assert (resolved["stage"] == "resolved") == full_recovery
        assert resolved["decisions"][-1]["chosen"]["kind"] == ("close" if full_recovery else "request_evidence")
        record, = resolved["recovery"]
        calculation = record["verdict"]["window"]["calculation"]
        assert record["verdict"]["window"]["status"] == status
        restored = calculation["restored_fraction"]
        assert restored >= .80 if status == "recovered" else restored < .45
        accepted = [item["sample"] for item in record["verdict"]["window"]["post_evidence"] if item["pi"] is not None]
        assert len(accepted) >= 15
        assert datetime.fromisoformat(accepted[0]["farm_time"]) >= datetime.fromisoformat(after["returned_at_farm"]) + timedelta(minutes=5)
        assert len([task for task in resolved["tasks"] if task["kind"] == "recovery_interpretation"]) == 1
        if action == "cleaning_test_section":
            assert any(check["outcome"] == "pass" for check in record["verdict"]["window"]["checks"])
            assert resolved["asset_id"] == "B02"
        else:
            assert record["verdict"]["verified_at"] > after["returned_at_farm"]
        assert calculation["n_eff_post"] >= 15
        assert len(resolved["decisions"]) == 3
        profiles = {
            role: client.get(f"/api/agents/{role}/profile", params={"case_id": case["id"]}).json()
            for role in ("farm_manager", "platform_engineer", "field_ops_manager")
        }
        for role, profile in profiles.items():
            facts = profile["memory"]["facts"]
            assert profile["checkpoint"]["case_id"] == case["id"]
            assert len(facts) == int(full_recovery)
            projection = (tmp_path / "agents" / role / "memory.md").read_text()
            if full_recovery:
                fact, = facts
                case_cause = "supported" if supported else "inconclusive"
                assert (fact["case_id"], fact["asset_id"], fact["action"], fact["cause_status"]) == (
                    case["id"], "B02", "cleaning_block", case_cause,
                )
                assert fact["calculation"]["pi_after"] == calculation["pi_after"]
                assert {record["verdict"]["id"], cleaning["id"]} <= set(fact["evidence_ids"])
                occurrence = next(task for task in resolved["tasks"] if task["kind"] == "recovery_interpretation")
                closure = resolved["decisions"][-1]
                assert (fact["interpretation_task_id"], fact["closure_task_id"], fact["closure_decision_id"]) == (
                    occurrence["id"], closure["task_id"], closure["id"],
                )
                assert {occurrence["id"], closure["task_id"], closure["id"]} <= set(fact["evidence_ids"])
                attribution = next(item for item in fact["cause_attributions"] if item["disposition"] == case_cause)
                original = next(hypothesis for hypothesis in resolved["hypotheses"] if hypothesis["id"] == attribution["hypothesis_id"])
                assert attribution["author_id"] == "platform_engineer"
                assert attribution["evidence_for"] == original["evidence_for"]
                assert attribution["evidence_against"] == original["evidence_against"]
                assert fact["id"] in projection and fact["evidence_ids"][0] in projection
                assert profile["learning_outcome"] == "learned"
            else:
                assert ":memory:" not in projection
        assert work()["jobs"][1]["charged_usd"] == quote
        order = next(task for task in resolved["tasks"] if task["causation_id"] == cleaning["assignment_id"])
        tool_receipts = order["runtime_observed"]["tools"]
        assert [(tool["operation"], tool["evidence_id"]) for tool in tool_receipts] == [
            ("request_inspection", cleaning["id"]), ("request_inspection", cleaning["id"]),
        ]
        if full_recovery:
            profile_path = "/api/agents/farm_manager/profile"
            assert client.get(profile_path, params={"asset_id": "B03"}).json()["memory"]["facts"] == []
            assert len(client.get(profile_path, params={"asset_id": "B02"}).json()["memory"]["facts"]) == 1
            with connect(database) as db:
                assert db.execute("SELECT count(*) FROM role_memory WHERE case_id = ?", (case["id"],)).fetchone()[0] == 3
                assert db.execute("SELECT count(*) FROM role_memory_outcomes WHERE case_id = ?", (case["id"],)).fetchone()[0] == 3
            assert command(client, "reset", clock(client)).status_code == 200
            historical = send_group(client, "historical", "Find B02 history.", asset_id="B02").json()
            assert settled_chat(client, historical["task_id"])["task"]["state"] == "done"
            old, = history[-1]["cases"]
            assert (old["case_id"], old["validity"]) == (case["id"], "historical")
            retained, = history[-1]["facts"]
            assert retained["validity"] == "historical_outcome" and retained["verdict_id"] == record["verdict"]["id"]
            active_prompt = decode_prompt(prompts[0])
            assert not active_prompt["Current attributed request and protected context"]["case_id"]
            assert "Optional completed conversation exchanges" not in active_prompt
            assert case["id"] not in json.dumps(active_prompt) and "cleaning_block" not in json.dumps(active_prompt)
            assert case["id"] in json.dumps(output_json(prompts[1])["data"])
            consultation = send_group(client, "fresh-peer", "Ask Platform to assess this asset.", asset_id="B02").json()
            settled = settled_chat(client, consultation["task_id"])
            assert settled["task"]["state"] == "done"
            child, = [body for body in prompts if "Read-only specialist consultation." in body["instructions"]]
            assert case["id"] not in json.dumps(child["input"]) and "cleaning_block" not in json.dumps(child["input"])

            from tests.test_agent_memory import correct
            group = {"id": "solar-operations"}
            patch = {"scope": "shared", "fact_id": retained["id"], "expected_revision": 1,
                     "reason": "The outcome needs an operator evidence review."}
            assert correct(client, group, "foreign", patch, mentions=["farm_manager"], persona="bob").status_code == 403
            assert correct(client, group, "wrong-role", patch, mentions=["platform_engineer"]).status_code == 404
            assert correct(client, group, "stale", {**patch, "expected_revision": 2}, mentions=["farm_manager"]).status_code == 409
            corrected = correct(client, group, "retract", patch, mentions=["farm_manager"])
            assert corrected.status_code == 202, corrected.text
            audit = corrected.json()["memory_correction"]
            assert (audit["actor_id"], audit["before"]["status"], audit["after"]["status"], audit["after"]["revision"]) == (
                "alice", "verified", "retracted", 2,
            )
            assert audit["before"]["evidence_ids"] == audit["after"]["evidence_ids"]
            assert client.get(MESSAGES, params={"message_ids": historical["message_id"]}).json()["turns"] == []
            assert '"status": "retracted"' in (tmp_path / "agents/farm_manager/memory.md").read_text()
            with connect(database) as db, db:
                db.execute("DELETE FROM demo_grants WHERE role = 'engineer' AND source_id = 'synthetic-telemetry'")
            revoked = send_group(client, "revoked", "Find B02 history after a grant change.", asset_id="B02").json()
            assert settled_chat(client, revoked["task_id"])["task"]["state"] == "done"
            assert history[-1]["facts"] == history[-1]["cases"] == []
            with connect(database) as db, db:
                db.execute("""INSERT INTO demo_grants
                    SELECT id, 'engineer', 'farm-inspection', 'synthetic-telemetry' FROM demo_workspace""")
            replay_to(client, wall, 514)
            reset_case, = client.get("/api/cases").json()["cases"]
            assert reset_case["id"] != case["id"] and reset_case["budget_id"] == case["budget_id"]
            reset_work = client.get(f"/api/cases/{reset_case['id']}/inspections").json()
            assert reset_work["incurred_case_usd"] == 1080 and reset_work["case_cap_usd"] == 2000
            assert all(job["quote"]["inspection_type"] != "cleaning_block" for job in reset_work["jobs"])


def start_soiling(client, wall):
    replay_to(client, wall, 514)
    case, = client.get("/api/cases").json()["cases"]
    path = f"/api/cases/{case['id']}"
    work = lambda: client.get(path + "/inspections").json()
    eventually(work, lambda view: len(view["jobs"]) == 1)
    eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
    replay_to(client, wall, 540)
    return case, path, work


@pytest.mark.parametrize(("omit_contract", "wrong_scope", "case_cap", "failure"), [
    (True, False, 2000, "recovery_contract_required"),
    (False, True, 2000, "out_of_scope"),
    (False, False, 800, "restoration_unavailable"),
])
def test_prerequisites_scope_and_original_allowance_block_a_restorative_job(
    tmp_path, monkeypatch, omit_contract, wrong_scope, case_cap, failure,
):
    scope_proxy(monkeypatch)
    wall = WallClock()
    proxy = soiling_proxy([], action="cleaning_test_section" if wrong_scope else "cleaning_block",
                         omit_contract=omit_contract, wrong_scope=wrong_scope)
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(physical_case_cap_usd=case_cap),
                     platform_transport=httpx.MockTransport(proxy), manager_enabled=True)
    with TestClient(app) as client:
        _, path, work = start_soiling(client, wall)
        def failed(view):
            return any((task.get("last_outcome") or {}).get("code") == failure for task in view["tasks"])

        result = eventually(lambda: client.get(path).json(), failed, seconds=8)
        assert len(work()["jobs"]) == 1
        assert work()["reserved_case_usd"] == 0 and work()["incurred_case_usd"] == 80
        assert result["stage"] != "awaiting_verification"
        if wrong_scope:
            assert work()["assignments"][-1]["target_ids"] == ["B02-I01-M04"]
        else:
            assert len(work()["assignments"]) == 1


def test_bob_stops_booked_cleaning_before_attendance(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                     platform_transport=httpx.MockTransport(soiling_proxy([])), manager_enabled=True)
    with TestClient(app) as client:
        case, path, work = start_soiling(client, wall)
        job = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][1]
        earlier = clock(client)
        target = path + f"/inspections/{job['assignment_id']}/stop"
        body = {"run_id": case["run_id"], "replay_version": earlier["version"]}
        assert client.post(target, params={"demo_persona_id": "bob"}, json=body).status_code == 204
        resume = path + "/inspections/resume"
        stop = next(hold for hold in client.get(path).json()["holds"] if hold["id"].endswith(":inspection-stop"))
        resume_body = {**body, "stop_generation": stop["stop_generation"]}
        assert client.post(resume, params={"demo_persona_id": "bob"}, json=resume_body).status_code == 403
        assert work()["jobs"][1]["status"] == "cancelled"
        assert work()["jobs"][1]["charged_usd"] == 0 and work()["reserved_case_usd"] == 0
        assert work()["calendar"][1]["scheduled_job_id"] is None
        replay_to(client, wall, earlier["tick"] + 4)
        detail = client.get(path).json()
        assert any(hold["actor_id"] == "bob" and not hold["released_at"] for hold in detail["holds"])
        assert detail["recovery"][0]["service"] is None
        assert client.post(resume, json=resume_body).status_code == 204
        assert work()["jobs"][1]["status"] == "cancelled"


def test_attending_cleaning_survives_restart_and_crew_contention(tmp_path, monkeypatch):
    from tests.test_inspection_jobs import demo_request

    scope_proxy(monkeypatch)
    wall = WallClock()

    def app():
        return create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                          platform_transport=httpx.MockTransport(soiling_proxy([])), manager_enabled=True)

    with TestClient(app()) as client:
        case, path, work = start_soiling(client, wall)
        job = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][1]
        detail = lambda: client.get(path).json()
        eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        assert client.post(path + "/inspections/demo-assignments", json=demo_request(
            client, detail(), "ground_visual", "B02-I01",
        )).status_code == 202
        eventually(detail, lambda item: any((t.get("last_outcome") or {}).get("code") == "resource_busy"
                                            for t in item["tasks"]), seconds=8)
        assert len(work()["jobs"]) == 2 and work()["reserved_case_usd"] == 1000
        now = clock(client)
        starts = now["tick"] + (datetime.fromisoformat(job["starts_at_farm"]) - datetime.fromisoformat(now["farm_time"])) // timedelta(minutes=1)
        replay_to(client, wall, starts)
        assert work()["jobs"][1]["status"] == "attending"

    with TestClient(app()) as client:
        assert clock(client)["state"] == "paused"
        work = lambda: client.get(path + "/inspections").json()
        assert work()["jobs"][1]["id"] == job["id"] and work()["reserved_case_usd"] == 1000
        assert command(client, "resume", clock(client)).status_code == 200
        replay_to(client, wall, starts + 240)
        restored = work()["jobs"][1]
        assert restored["id"] == job["id"] and restored["status"] == "completed"
        assert restored["charged_usd"] == 1000 and work()["incurred_case_usd"] == 1080
        assert restored["service_comparison"]["physical_dc_delta_kw"] > 300
        detail = client.get(path).json()
        assert detail["recovery"][0]["service"]["id"] == job["id"]


def test_curtailed_return_keeps_physical_gain_and_expires_inconclusive(tmp_path, monkeypatch):
    from backend.recovery_contracts import RecoveryCriteria
    from backend.replay_fixture import ExportWindow

    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(
        tmp_path / "farm.sqlite3", monotonic=wall,
        replay_fixture=soiling_demo(power_noise=0, export_limits=(ExportWindow(start_tick=777, end_tick=850, limit_kw=2000),)),
        recovery_criteria=RecoveryCriteria(version="soiling-test-25-minute-expiry", expiry_minutes=25),
        platform_transport=httpx.MockTransport(soiling_proxy([], verdict="inconclusive")), manager_enabled=True,
    )
    with TestClient(app) as client:
        _, path, work = start_soiling(client, wall)
        job = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][1]
        now = eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        due = now["tick"] + (datetime.fromisoformat(job["due_at_farm"]) - datetime.fromisoformat(now["farm_time"])) // timedelta(minutes=1)
        replay_to(client, wall, due)
        applied = work()["jobs"][1]
        assert applied["service_comparison"]["physical_dc_delta_kw"] > 300
        assert applied["service_comparison"]["delivered_export_delta_kw"] == 0
        wall.seconds += 26
        result = eventually(lambda: client.get(path).json(), lambda view: len(view["decisions"]) == 3, seconds=12)
        assert result["stage"] == "decision_ready"
        assert result["decisions"][-1]["chosen"]["kind"] == "request_evidence"
        verification, = result["recovery"]
        assert verification["state"] == "expired"
        assert verification["verdict"]["window"]["status"] == "inconclusive"
        assert verification["verdict"]["window"]["calculation"]["n_eff_post"] == 0
        assert any("ac_curtailment" in row["reasons"] for row in verification["verdict"]["window"]["post_evidence"])


def test_attending_cleaning_yields_to_pause_and_preserves_case_hold(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                     platform_transport=httpx.MockTransport(soiling_proxy([])), manager_enabled=True)
    with TestClient(app) as client:
        case, path, work = start_soiling(client, wall)
        job = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][1]
        now = eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        starts = now["tick"] + (datetime.fromisoformat(job["starts_at_farm"]) - datetime.fromisoformat(now["farm_time"])) // timedelta(minutes=1)
        replay_to(client, wall, starts)
        current = clock(client)
        assert client.post(path + f"/inspections/{job['assignment_id']}/stop", params={"demo_persona_id": "bob"},
                           json={"run_id": case["run_id"], "replay_version": current["version"]}).status_code == 204
        paused = command(client, "pause", current).json()
        wall.seconds += 250
        assert clock(client)["tick"] == starts
        assert work()["jobs"][1]["status"] == "attending"
        assert command(client, "resume", paused).status_code == 200
        replay_to(client, wall, starts + 240)
        detail = client.get(path).json()
        assert detail["stage"] == "awaiting_verification"
        assert any(hold["actor_id"] == "bob" and hold["released_at"] is None for hold in detail["holds"])
        assert work()["jobs"][1]["charged_usd"] == 1000


def test_manager_remains_within_context_after_repeated_planning_reads(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                     platform_transport=httpx.MockTransport(soiling_proxy([], repeat_planning_reads=True)),
                     manager_enabled=True)
    with TestClient(app) as client:
        _, path, work = start_soiling(client, wall)
        detail = lambda: client.get(path).json()
        decided = eventually(detail, lambda item: any(task["manager_trigger"] == "inspection_synthesis"
                             and task["state"] in ("done", "blocked") for task in item["tasks"]))
        decision = next(task for task in decided["tasks"] if task["manager_trigger"] == "inspection_synthesis")
        assert decision["state"] == "done", decision["last_outcome"]
        tools = decision["runtime_observed"]["tools"]
        assert [tool["operation"] for tool in tools if tool["status"] == "ok"] == [
            "compare_action_options",
        ]
        assert sum(tool["code"] == "already_read" for tool in tools) == 3
        assert len(eventually(work, lambda item: len(item["jobs"]) == 2)["jobs"]) == 2


def test_reset_releases_uncompleted_cleaning_reservation_and_retains_survey_charge(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                     platform_transport=httpx.MockTransport(soiling_proxy([])), manager_enabled=True)
    with TestClient(app) as client:
        case, _, work = start_soiling(client, wall)
        job = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][1]
        now = eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        starts = now["tick"] + (datetime.fromisoformat(job["starts_at_farm"]) - datetime.fromisoformat(now["farm_time"])) // timedelta(minutes=1)
        replay_to(client, wall, starts)
        assert work()["jobs"][1]["status"] == "attending"
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        replayed_case, = client.get("/api/cases").json()["cases"]
        assert replayed_case["budget_id"] == case["budget_id"]
        replayed_work = client.get(f"/api/cases/{replayed_case['id']}/inspections").json()
        assert replayed_work["incurred_case_usd"] == 80
        assert replayed_work["case_cap_usd"] == 2000


def test_full_role_memory_keeps_closed_case_and_complete_unicode_provenance(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    database = tmp_path / "farm.sqlite3"
    app = create_app(database, monotonic=wall, replay_fixture=soiling_demo(power_noise=0),
                     platform_transport=httpx.MockTransport(soiling_proxy([])), manager_enabled=True)
    with TestClient(app) as client:
        case, path, work = start_soiling(client, wall)
        # An existing archive is the starting state. Use two distinct limits and
        # drive the next append through the normal numerical/Manager closure.
        with connect(database) as db, db:
            for number in range(40):
                prior = f"archive-cap-{number}"
                db.execute("""
                    INSERT INTO operational_cases
                    SELECT ?, workspace_id, 'archived-cap-run', 'B04', category, 'resolved', ?, ?, NULL,
                        json_set(record,'$.id',?,'$.run_id','archived-cap-run','$.asset_id','B04','$.stage','resolved')
                    FROM operational_cases WHERE id = ?
                """, (prior, number, number, prior, case["id"]))
                payload = {
                    "case_id": prior, "run_id": "archived-cap-run", "asset_id": "B04", "affected_footprint": ["B04"],
                    "action": "no_repair", "contract_id": f"{prior}:contract", "verdict_id": f"{prior}:verdict",
                    "result": "consistent", "cause_status": "supported", "verified_at": "2026-01-01T09:00:00Z",
                    "evidence_ids": [f"{prior}:verdict"], "source_ids": ["synthetic-telemetry"],
                    "configuration": {"template": "verified-outcome-v1"},
                    "calculation": {"id": f"{prior}:calculation", "version": "v1", "pi_ref": 1.0,
                                    "pi_before": None, "pi_after": 1.0, "healthy_scatter": None,
                                    "n_eff_ref": 15, "n_eff_pre": 0, "n_eff_post": 15},
                    "limitations": [""], "validity": "historical_outcome",
                }
                if number == 0:
                    base = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
                    remaining = 12_000 - len(base.encode("utf-8"))
                    unicode_limit = "界" * (remaining // 3) + "x" * (remaining % 3)
                    payload["limitations"] = [unicode_limit]
                    full = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
                    assert len(full) < len(full.encode("utf-8")) == 12_000
                    db.execute("""
                        INSERT INTO role_memory (workspace_id, role_id, id, case_id, record)
                        SELECT workspace_id, 'farm_manager', ?, id, ? FROM operational_cases WHERE id = ?
                    """, (f"{prior}:manager", full, prior))
                payload["limitations"] = ["Qualified archive."]
                db.execute("""
                    INSERT INTO role_memory (workspace_id, role_id, id, case_id, record)
                    SELECT workspace_id, 'field_ops_manager', ?, id, ? FROM operational_cases WHERE id = ?
                """, (f"{prior}:field", json.dumps(payload, separators=(",", ":")), prior))

        eventually(work, lambda view: len(view["jobs"]) == 2)
        eventually(lambda: clock(client), lambda view: not view.get("diagnostic_hold_task_id"))
        wall.seconds += 1050 - clock(client)["tick"]
        closed = eventually(lambda: client.get(path).json(), lambda view: view["stage"] == "resolved", seconds=15)
        assert closed["recovery"][0]["verdict"]["window"]["status"] == "recovered"
        for role, expected, entries in (("farm_manager", "full", 1), ("platform_engineer", "learned", 1),
                                        ("field_ops_manager", "full", 40)):
            view = client.get(f"/api/agents/{role}/profile", params={"case_id": case["id"]}).json()
            assert view["learning_outcome"] == expected
            assert view["memory"]["usage"]["entries"] == entries
            assert view["memory"]["usage"]["max_entries"] == 40
            assert view["memory"]["usage"]["full_cases"] == int(expected == "full")
        all_manager = client.get("/api/agents/farm_manager/profile").json()
        assert all_manager["memory"]["usage"]["bytes"] == 12_000
        assert all_manager["memory"]["facts"][0]["limitations"] == [unicode_limit]
        assert "界" in (tmp_path / "agents/farm_manager/memory.md").read_text()
