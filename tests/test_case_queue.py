import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.replay_fixture import ReplayFixture
from tests.test_replay import WallClock, clock, command, observations, wait_for_tick

QUEUE = "/api/cases"


def replay_to(client, wall, tick):
    current = clock(client)
    if current["state"] == "ready":
        assert command(client, "start", current).status_code == 200
    wall.seconds += tick - current["tick"]
    return wait_for_tick(client, tick)


def test_localized_loss_opens_one_platform_case_and_appends_observations(tmp_path):
    from backend.replay_fixture import InverterWindow

    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_windows=(
        InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=530, output_fraction=0.65),
    ))
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        assert client.get(QUEUE).json()["cases"] == []
        replay_to(client, wall, 513)
        assert client.get(QUEUE).json()["cases"] == []
        current = replay_to(client, wall, 514)
        first, = client.get(QUEUE).json()["cases"]
        assert first["run_id"] == current["run_id"]
        assert first["asset_id"] == "B02-I03"
        assert first["stage"] == "triage"
        assert first["onset_tick"] == 512
        bad = observations(client, "B02-I03")["ac_power"]["value"]
        peer = observations(client, "B02-I04")["ac_power"]["value"]
        assert bad < 0.7 * peer
        replay_to(client, wall, 521)
        case, = client.get(QUEUE, params={"demo_persona_id": "bob"}).json()["cases"]
        assert case["id"] == first["id"]
        detail = client.get(f"{QUEUE}/{case['id']}").json()
        task, = detail["tasks"]
        assert (task["recipient"], task["state"], task["kind"]) == ("platform_engineer", "ready", "diagnostic")
        assert task["causation_id"] == detail["causation_id"]
        loss_ticks = [item["tick"] for item in detail["evidence"] if item["rule"] == "loss"]
        assert loss_ticks == list(range(512, 522))
        assert detail["milestones"]["detected_at"] == current["farm_time"]
        assert all(detail["milestones"][key] is None for key in (
            "attended_at", "work_completed_at", "returned_to_service_at", "verified_outcome_at",
        ))
        for key in ("output_fraction", "inverter_windows", "ground_truth", "seed", "transmission"):
            assert key not in str(detail)


def test_low_biased_poa_opens_a_reference_case_without_a_production_loss(tmp_path):
    from backend.replay_fixture import IrradianceReference

    fixture = ReplayFixture(
        clouds=False, weather_gaps=(), poa_east=IrradianceReference(bias=-0.30, noise=0),
        poa_west=IrradianceReference(noise=0),
    )
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 519)
        east = observations(client, "WX-01")["poa_east"]["value"]
        assert east < 350
        assert observations(client, "B02-I03")["ac_power"]["value"] > 130
        ref_case, = client.get(QUEUE).json()["cases"]
        assert (ref_case["asset_id"], ref_case["category"]) == ("WX-01", "reference")
        detail = client.get(f"{QUEUE}/{ref_case['id']}").json()
        assert {item["rule"] for item in detail["evidence"]} == {"reference_disagreement"}
        assert {item["trusted_reference"] for item in detail["evidence"]} == {"poa_west"}
        assert len(detail["tasks"]) == 1


def test_shared_poa_disagreement_cannot_authorize_an_equipment_conclusion(tmp_path):
    from backend.replay_fixture import InverterWindow, IrradianceReference

    fixture = ReplayFixture(
        clouds=False, weather_gaps=(), poa_east=IrradianceReference(bias=0.25, noise=0),
        poa_west=IrradianceReference(bias=0.25, noise=0),
        inverter_windows=(InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=525, output_fraction=0.65),),
    )
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 520)
        ref_case, = client.get(QUEUE).json()["cases"]
        assert (ref_case["asset_id"], ref_case["evidence_quality"]) == ("WX-01", "inconclusive")
        detail = client.get(f"{QUEUE}/{ref_case['id']}").json()
        assert all(item["rule"] == "reference_inconclusive" and item["trusted_reference"] is None
                   for item in detail["evidence"])
        hold, = detail["holds"]
        assert hold["affects"] == ["field_work", "closure"]
        assert hold["released_at"] is None
        assert detail["tasks"][0]["state"] == "ready"


@pytest.mark.parametrize("quality", ["stale", "missing"])
def test_unavailable_inverter_reduces_meter_coverage_without_inventing_zero_power(tmp_path, quality):
    from backend.replay_fixture import InverterGap

    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_gaps=(
        InverterGap(asset_id="B02-I03", channel="ac_power", start_tick=512, end_tick=520, quality=quality),
    ))
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 512)
        assert client.get(QUEUE).json()["cases"] == []
        current = replay_to(client, wall, 513)
        queue = client.get(QUEUE).json()
        case, = queue["cases"]
        assert (case["category"], case["asset_id"], case["evidence_quality"]) == ("telemetry", "B02-I03", quality)
        assert case["milestones"]["detected_at"] == current["farm_time"]
        report = queue["meter_reconciliation"]
        assert report["state"] == "incomplete"
        assert report["covered_inverters"] == 31
        assert report["missing_inverter_ids"] == ["B02-I03"]
        assert report["residual_fraction"] is None
        assert report["measured_export_kw"] > 3800
        assert observations(client, "FARM-01")["inverter_ac_total"]["value"] is None
        detail = client.get(f"{QUEUE}/{case['id']}").json()
        assert {item["rule"] for item in detail["evidence"]} == {quality, "meter_coverage"}
        assert len(detail["tasks"]) == 1
        replay_to(client, wall, 520)
        queue = client.get(QUEUE).json()
        assert queue["meter_reconciliation"]["state"] == "consistent"
        assert queue["meter_reconciliation"]["missing_inverter_ids"] == []
        assert queue["cases"][0]["stage"] == "triage"


def test_trip_and_zero_evidence_correlate_while_ordinary_curtailment_abstains(tmp_path):
    from backend.replay_fixture import ExportWindow, InverterWindow

    fixture = ReplayFixture(
        clouds=False, weather_gaps=(), export_limits=(ExportWindow(start_tick=510, end_tick=540, limit_kw=2400),),
        inverter_windows=(
            InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=525, tripped=True),
            InverterWindow(asset_id="B04-I01", start_tick=512, end_tick=525, output_fraction=0),
        ),
    )
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 512)
        trip, = client.get(QUEUE).json()["cases"]
        detail = client.get(f"{QUEUE}/{trip['id']}").json()
        assert [item["rule"] for item in detail["evidence"]] == ["alarm"]
        replay_to(client, wall, 517)
        cases = {case["asset_id"]: case for case in client.get(QUEUE).json()["cases"]}
        assert set(cases) == {"B02-I03", "B04-I01"}
        assert cases["B02-I03"]["id"] == trip["id"]
        for asset, expected_rules in (("B02-I03", {"alarm", "unexpected_zero"}), ("B04-I01", {"unexpected_zero"})):
            detail = client.get(f"{QUEUE}/{cases[asset]['id']}").json()
            assert len(detail["tasks"]) == 1
            assert {row["rule"] for row in detail["evidence"]} == expected_rules


def test_curtailed_ac_stays_ineligible_but_same_block_dc_peers_show_loss(tmp_path):
    from backend.replay_fixture import ExportWindow, InverterWindow

    fixture = ReplayFixture(
        clouds=False, weather_gaps=(), export_limits=(ExportWindow(start_tick=510, end_tick=540, limit_kw=2500),),
        inverter_windows=(InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=525, output_fraction=0.63),),
    )
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 519)
        assert observations(client, "CTRL-01")["state"]["value"] == "Curtailing"
        case, = client.get(QUEUE).json()["cases"]
        assert case["asset_id"] == "B02-I03"
        detail = client.get(f"{QUEUE}/{case['id']}").json()
        assert all(item["rule"] == "loss" and "DC" in item["summary"] for item in detail["evidence"])
        assert "B02-I04:dc_power" in {sample["sample_id"] for sample in detail["evidence"][0]["samples"]}


def test_cloud_drop_forms_one_episode_and_requires_an_explicit_investigation(tmp_path):
    from backend.replay_fixture import CloudWindow

    fixture = ReplayFixture(clouds=False, weather_gaps=(), cloud_windows=(
        CloudWindow(start_tick=520, end_tick=540, poa_fraction=0.66),
    ))
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 519)
        before = {asset: observations(client, asset)["inverter_ac_total"]["value"]
                  for asset in ("B01", "B02", "B03", "B04")}
        current = replay_to(client, wall, 529)
        queue = client.get(QUEUE).json()
        episode, = queue["weather_episodes"]
        assert episode["onset_tick"] == 520
        assert episode["affected_blocks"] == ["B01", "B02", "B03", "B04"]
        assert episode["explanation"] == "consistent"
        assert episode["ended_at"] is not None
        assert episode["case_id"] is None
        assert queue["cases"] == []
        for asset, previous in before.items():
            assert observations(client, asset)["inverter_ac_total"]["value"] < previous * 0.76
        route = f"{QUEUE}/weather/{episode['id']}/investigations"
        body = {"run_id": current["run_id"], "version": current["version"], "command_id": "investigate-cloud"}
        assert client.post(route, params={"demo_persona_id": "bob"}, json=body).status_code == 403
        submitted = client.post(route, json=body)
        assert submitted.status_code == 202
        case = submitted.json()
        assert case["asset_id"] == "FARM-01"
        assert case["category"] == "weather"
        assert case["actor_id"] == "alice"
        assert case["weather_episode_id"] == episode["id"]
        assert client.post(route, json=body).json()["id"] == case["id"]
        assert client.post(route, json={**body, "command_id": "another-click"}).json()["id"] == case["id"]
        queue = client.get(QUEUE).json()
        assert queue["weather_episodes"][0]["case_id"] == case["id"]
        assert len(queue["cases"]) == 1
        detail = client.get(f"{QUEUE}/{case['id']}").json()
        assert len(detail["tasks"]) == 1
        paused = command(client, "pause", current).json()
        assert paused["version"] != current["version"]
        assert client.post(route, json=body).json()["id"] == case["id"]
        assert client.post(route, json={**body, "command_id": "stale-new-click"}).status_code == 409
        assert [row["rule"] for row in detail["evidence"]].count("operator_request") == 1
        assert {row["asset_id"] for row in detail["evidence"] if row["rule"] == "weather_drop"} == set(before)


def test_weather_keeps_localized_loss_separate_and_collapses_common_residual(tmp_path):
    from backend.replay_fixture import CloudWindow, InverterWindow

    wave = CloudWindow(start_tick=520, end_tick=540, poa_fraction=0.66)
    localized = InverterWindow(asset_id="B02-I03", start_tick=520, end_tick=540, output_fraction=0.70)
    for label, fixture in (
        ("localized", ReplayFixture(clouds=False, weather_gaps=(), cloud_windows=(wave,), inverter_windows=(localized,))),
        ("common", ReplayFixture(clouds=False, weather_gaps=(), inverter_windows=tuple(
            InverterWindow(asset_id=f"B{block:02}-I{index:02}", start_tick=520, end_tick=540, output_fraction=0.68)
            for block in range(1, 5) for index in range(1, 9)
        ))),
    ):
        wall = WallClock()
        with TestClient(create_app(tmp_path / f"{label}.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
            replay_to(client, wall, 527)
            queue = client.get(QUEUE).json()
            episode, = queue["weather_episodes"]
            case, = queue["cases"]
            detail = client.get(f"{QUEUE}/{case['id']}").json()
            assert len(detail["tasks"]) == 1
            if label == "localized":
                assert (case["category"], case["asset_id"]) == ("equipment", "B02-I03")
                assert case["weather_episode_id"] == episode["id"]
                assert episode["case_id"] is None
                assert episode["explanation"] == "consistent"
            else:
                assert (case["category"], case["asset_id"]) == ("weather", "FARM-01")
                assert episode["case_id"] == case["id"]
                assert episode["explanation"] == "unexplained"
                assert {item["asset_id"] for item in detail["evidence"] if item["rule"] == "weather_residual"} == {
                    "B01", "B02", "B03", "B04",
                }


def test_case_persists_evidence_context_across_restart_and_isolates_reset(tmp_path):
    from backend.replay_fixture import InverterWindow

    path = tmp_path / "farm.sqlite3"
    wall = WallClock()
    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_windows=(
        InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=520, output_fraction=0.65),
    ))
    with TestClient(create_app(path, monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 515)
        case, = client.get(QUEUE).json()["cases"]
        route = f"{QUEUE}/{case['id']}"
        detail = client.get(route).json()
        proposed, = detail["hypotheses"]
        assert proposed["state"] == "proposed"
        assert proposed["evidence_for"]
        assert proposed["next_discriminating_test"]
        assert any(
            sample["dataset_id"] == "healthy-calibration-2026-12-01"
            for item in detail["evidence"] for sample in item["samples"]
        )
        assert client.post(f"{route}/resolve", json={"stage": "resolved"}).status_code in (404, 405)
        assert client.get(route).json()["stage"] == "triage"

    with TestClient(create_app(path, monotonic=wall)) as client:
        assert client.get(route).json() == detail
        assert clock(client)["state"] == "paused"
        assert command(client, "reset", clock(client)).status_code == 200
        assert client.get(QUEUE).json()["cases"] == []
        assert client.get(route).status_code == 404
        replay_to(client, wall, 515)
        new, = client.get(QUEUE).json()["cases"]
        assert new["id"] != case["id"]
        assert new["recurrence_of"] is None


def test_correlation_uses_run_onset_and_electrical_footprint_without_resetting_budget():
    from backend.case_correlation import CaseEpisode, correlate_episode

    history = [
        CaseEpisode("first-inverter", "run", "B02-I03", "equipment", "closed_unresolved", 512, 520, "budget-first"),
        CaseEpisode("nearby-inverter", "run", "B02-I04", "equipment", "triage", 538, 540, "budget-other"),
        CaseEpisode("prior-reset", "old-run", "B02-I03", "equipment", "resolved", 538, 540, "budget-old"),
    ]
    ongoing = correlate_episode(history, "run", "B02-I03", "equipment", 519, 521)
    assert ongoing.attach_to == "first-inverter"
    recurring = correlate_episode(history, "run", "B02-I03", "equipment", 538, 540)
    assert recurring.attach_to is None
    assert recurring.recurrence_of == "first-inverter"
    assert recurring.budget_id == "budget-first"

    open_history = [*history, CaseEpisode(
        "new-inverter", "run", "B02-I03", "equipment", "triage", 538, 540, "budget-first",
    )]
    repeat = correlate_episode(open_history, "run", "B02-I03", "equipment", 540, 543)
    assert repeat.attach_to == "new-inverter"


def test_healthy_day_with_spatial_weather_clipping_and_curtailment_stays_free_of_equipment_cases(tmp_path):
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall)) as client:
        replay_to(client, wall, 825)
        queue = client.get(QUEUE).json()
        case, = queue["cases"]
        assert (case["category"], case["asset_id"], case["evidence_quality"]) == ("telemetry", "WX-01", "stale")
        detail = client.get(f"{QUEUE}/{case['id']}").json()
        assert {item["subject"] for item in detail["evidence"]} == {"poa_west"}
        assert queue["meter_reconciliation"]["state"] == "consistent"
        assert queue["meter_reconciliation"]["covered_inverters"] == 32


def test_cloud_drop_preserves_a_block_wide_electrical_contradiction(tmp_path):
    from backend.replay_fixture import CloudWindow, InverterWindow

    fixture = ReplayFixture(
        clouds=False, weather_gaps=(),
        cloud_windows=(CloudWindow(start_tick=520, end_tick=540, poa_fraction=0.68),),
        inverter_windows=tuple(
            InverterWindow(asset_id=f"B02-I{index:02}", start_tick=520, end_tick=540, output_fraction=0.65)
            for index in range(1, 9)
        ),
    )
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 527)
        queue = client.get(QUEUE).json()
        episode, = queue["weather_episodes"]
        case, = queue["cases"]
        assert (case["asset_id"], case["category"], case["weather_episode_id"]) == ("B02", "equipment", episode["id"])
        assert episode["case_id"] is None
        detail = client.get(f"{QUEUE}/{case['id']}").json()
        assert len(detail["tasks"]) == 1
        assert all(item["rule"] == "loss" and item["asset_id"] == "B02" for item in detail["evidence"])
