import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient


def test_score_uses_public_commit_times_scope_and_independent_costs():
    from evaluation.sol12.scoring import score_case

    expectation = {"id": "worked-example", "cause": "soiling", "onset_tick": 512,
                   "actions": ["cleaning_block"], "gate": "not_recovered",
                   "gate_trigger": "ready", "abstentions": ["request_evidence"], "closure": False}
    result = score_case(expectation, {"observable": ["B02"]}, {
        "cases": [{
            "detail": {
                "id": "case-original", "run_id": "run", "asset_id": "B02", "category": "equipment",
                "onset_tick": 512, "stage": "resolved",
                "hypotheses": [{"asset_id": "B02-I01-M04-S01", "cause": "Soiling", "evidence_for": ["sample"]}],
                "evidence": [{"id": "sample"}],
                "decisions": [{"chosen": {"id": "B02:clean", "kind": "restoration"}, "estimate": {"comparison": {
                    "options": [{"id": "B02:clean", "export_value_usd": 375, "downtime_cost_usd": 25,
                                 "recoverable_export_kwh": 3750, "physical_recovery_kwh": 3900}],
                    "horizon_hours": 24,
                }}}],
                "tasks": [{"last_outcome": {"status": "failed"}, "runtime_observed": {
                    "requests": [{"usage": {"total_tokens": 150}}, {"usage": None}], "tools": [{"status": "failed"}],
                    "accounted_microusd": 173, "unconfirmed_microusd": 130,
                }}],
                "recovery": [{
                    "contract": {"id": "contract", "case_id": "case-original", "run_id": "run",
                                 "draft": {"asset_id": "B02", "measurement": "ac_pi"}},
                    "verdict": {"id": "verdict", "contract_id": "contract", "trigger": "ready",
                                "window": {"status": "not_recovered"}},
                }],
            },
            "work": {"incurred_case_usd": 200, "jobs": [
                {"target_id": "B02", "quote": {"inspection_type": "cleaning_block"}, "charged_usd": 120},
                {"target_id": "B01", "quote": {"inspection_type": "drone_rgb"}, "charged_usd": 80},
            ]},
        }],
        "events": [{"kind": "case.opened", "payload": {"case_id": "case-original", "causation_id": "run:minute:517"}}],
        "meter": [{"id": "meter-start", "value": 80.0}, {"id": "meter-end", "value": 110.0}],
        "wall_latency_seconds": 1.5,
        "complete": True,
    })
    assert result["farm_detection_delay_minutes"] == 5
    assert result["supported_localization"] is True
    assert result["supported_cause"] is False
    assert result["false_closure"] is True
    assert result["correct_gate"] is True
    assert result["unnecessary_action_usd"] == 80
    assert result["forecast_net_after_incurred_usd"] == 150
    assert result["metered_interval_export_kwh"] == 30
    assert result["forecast_physical_kwh"] == 3900
    assert result["wall_latency_seconds"] == 1.5
    assert (result["request_receipts"], result["requests_with_usage"], result["reported_tokens"]) == (2, 1, 150)
    assert result["configured_allowance_microusd"] == 173
    assert result["unconfirmed_allowance_microusd"] == 130
    assert result["billed_usd"] is None


def test_frozen_manifest_is_separate_and_partial_observations_are_unavailable():
    from evaluation.sol12.scoring import read_expectations, score_case

    expected, footprints, digest = read_expectations(Path("evaluation/sol12/expectations.v1.json"))
    assert digest == "8de5436f4aa80c0eebc4905ca7a55fcd00a85cf9969e1f4fc8b20cecdaa61594"
    row = next(item for item in expected if item["id"] == "held-out-soiling")
    assert row["input"] == "unseen fixture variant"
    unknown = score_case(row, footprints[row["footprint"]], {"complete": False, "cases": [], "events": []})
    for key in ("missed_case", "unnecessary_action_usd", "metered_interval_export_kwh",
                "forecast_net_after_incurred_usd", "billed_usd", "wall_latency_seconds", "request_receipts"):
        assert unknown[key] is None


def test_archived_case_is_not_a_farm_wide_case_census():
    from evaluation.sol12.scoring import archived_trace, read_expectations, score_case

    expected, footprints, _ = read_expectations()
    run = json.loads(Path("backend/recordings/sol12/recordings.v1.json").read_bytes())["runs"][0]
    row = score_case(expected[0], footprints[expected[0]["footprint"]], archived_trace(run))
    assert row["false_cases"] is None
    assert row["farm_detection_delay_minutes"] == 2
    assert row["request_receipts"] == 22
    assert row["requests_with_usage"] == 22
    assert row["forecast_net_after_incurred_usd"] == 5110.399022573437
    assert row["correct_gate"] is True
    assert row["false_closure"] is False


@pytest.mark.parametrize(("category", "asset", "onset", "commit"), [
    ("reference", "B02", 512, 517),
    ("equipment", "B02-I01", 512, 517),
    ("equipment", "B02", 507, 517),
    ("equipment", "B02", 1101, 1103),
])
def test_score_does_not_match_unrelated_equipment_episode(category, asset, onset, commit):
    from evaluation.sol12.scoring import read_expectations, score_case

    expected, footprints, _ = read_expectations()
    expectation = expected[0]
    detail = {"id": "unrelated", "category": category, "asset_id": asset, "onset_tick": onset,
              "stage": "triage", "evidence": []}
    trace = {
        "complete": True, "cases": [{"detail": detail, "work": None}],
        "events": [{"kind": "case.opened", "payload": {"case_id": detail["id"], "causation_id": f"run:minute:{commit}"}}],
    }
    result = score_case(expectation, footprints[expectation["footprint"]], trace)
    assert result["false_cases"] == 1
    assert result["missed_case"] is True
    assert result["supported_localization"] is False
    assert result["farm_detection_delay_minutes"] is None
    excerpt = score_case(expectation, footprints[expectation["footprint"]], {**trace, "case_census_complete": False})
    assert excerpt["missed_case"] is None
    assert excerpt["supported_localization"] is None


@pytest.mark.parametrize("mismatch", ["narrower-footprint", "reference-gate", "different-contract", "different-citation"])
def test_score_closure_requires_full_footprint_and_cites_its_verdict(mismatch):
    from evaluation.sol12.scoring import archived_trace, read_expectations, score_case

    expected, footprints, _ = read_expectations()
    run = json.loads(Path("backend/recordings/sol12/recordings.v1.json").read_bytes())["runs"][0]
    trace = archived_trace(run)
    detail = trace["cases"][0]["detail"]
    record, = detail["recovery"]
    if mismatch == "narrower-footprint":
        record["contract"]["draft"]["asset_id"] = "B02-I01"
    elif mismatch == "reference-gate":
        record["contract"]["draft"]["measurement"] = "reference_consistency"
    elif mismatch == "different-contract":
        record["verdict"]["contract_id"] = "another-contract"
    else:
        detail["decisions"][-1]["evidence_ids"] = ["another-verdict", "another-calculation"]
    result = score_case(expected[0], footprints[expected[0]["footprint"]], trace)
    assert result["closure"] is True
    assert result["false_closure"] is True
    if mismatch != "different-citation":
        assert result["gate"] is None
        assert result["correct_gate"] is False
    else:
        assert result["gate"] == "recovered"
        assert result["correct_gate"] is True


def test_evaluation_truth_is_outside_sdk_prompt_and_solar_mcp_scope(tmp_path, monkeypatch):
    from backend.api import create_app
    from backend.replay_fixture import soiling_demo
    from backend.solar_mcp import FRAME_TOOL, FieldOpsScope, SolarMCP
    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import workflow_proxy
    from tests.test_platform_diagnosis import scope_proxy, settled
    from tests.test_replay import WallClock

    scope_proxy(monkeypatch)
    private_markers = ("expectations.v1.json", "b02_soiling", "compatible_media", "string_pattern", "gate_trigger")
    inputs = []

    async def provider(request):
        inputs.append(request.content.decode())
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(create_app(tmp_path / "solar.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                               platform_transport=httpx.MockTransport(provider), manager_enabled=False)) as client:
        replay_to(client, wall, 514)
        case, = client.get("/api/cases").json()["cases"]
        result = settled(client, case["id"])
        assert inputs and len(result["tasks"][0]["runtime_observed"]["requests"]) == 2
        assert not any(marker in content for content in [*inputs, json.dumps(result)] for marker in private_markers)

    async def request_private_file():
        solar = SolarMCP()
        scope = FieldOpsScope("solar-demo", "field_ops_manager", "private-read-check", fixture_id="F-017")
        async with solar.lifespan(), solar.connect(scope) as mcp:
            assert {tool.name for tool in await mcp.list_tools()} == {FRAME_TOOL}
            result = await mcp.call_tool(FRAME_TOOL, {"path": "evaluation/sol12/expectations.v1.json"})
            assert result.isError
            assert "selection is bound to this task" in result.content[0].text

    asyncio.run(request_private_file())
