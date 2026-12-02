import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.replay_fixture import ExportWindow, InverterWindow, ReplayFixture
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import eventually
from tests.test_manager_decisions import decision_reply, use_manager
from tests.test_platform_diagnosis import scope_proxy
from tests.test_replay import WallClock, observations


def replay_fixture(*, limit, cap_start=510, other=False, impaired=True, loss_end=1100):
    losses = [InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=loss_end, output_fraction=0.63)] if impaired else []
    if other:
        losses.append(InverterWindow(asset_id="B04-I01", start_tick=514, end_tick=1100, output_fraction=0.40))
    return ReplayFixture(clouds=False, power_noise=0, weather_gaps=(), inverter_windows=tuple(losses),
                         export_limits=(ExportWindow(start_tick=cap_start, end_tick=1100, limit_kw=limit),))


def decided(client, wall, asset="B02-I03"):
    replay_to(client, wall, 514)
    case_id = next(case["id"] for case in client.get("/api/cases").json()["cases"] if case["asset_id"] == asset)
    return eventually(lambda: client.get(f"/api/cases/{case_id}").json(), lambda value: bool(value["decisions"]))["decisions"][0]


@pytest.mark.parametrize("cap_start", [510, 515])
def test_curtailment_requires_observed_reconciled_pre_curtailment_power(tmp_path, monkeypatch, cap_start):
    scope_proxy(monkeypatch)
    fixture = replay_fixture(limit=2500, cap_start=cap_start)
    wall = WallClock()
    app = create_app(tmp_path / "decision.sqlite3", monotonic=wall, replay_fixture=fixture,
                     platform_transport=httpx.MockTransport(use_manager(decision_reply)), manager_enabled=True)
    with TestClient(app) as client:
        decision = decided(client, wall)
        if cap_start == 515:
            current = replay_to(client, wall, 515)
            case_id = next(case["id"] for case in client.get("/api/cases").json()["cases"] if case["asset_id"] == "B02-I03")
            url = f"/api/cases/{case_id}"
            case = client.get(url).json()
            assert client.post(url + "/decisions", json={
                "command_id": "check-new-grid-limit", "run_id": current["run_id"],
                "replay_version": current["version"], "case_revision": case["revision"],
            }).status_code == 202
            decision = eventually(lambda: client.get(url).json(), lambda value: len(value["decisions"]) == 2)["decisions"][1]
        estimate = decision["estimate"]
        assert observations(client, "CTRL-01")["state"]["value"] == "Curtailing"
        service = next(item for item in estimate["comparison"]["options"] if item["id"] == "inverter_cooling_service:B02-I03")
        if cap_start == 510:
            assert "pre_curtailment_baseline" in service["missing_fields"]
            assert service["recoverable_export_kwh"] is None
            assert estimate["repeating_profile"] == []
        else:
            assert service["missing_fields"] == []
            hour = estimate["repeating_profile"][8]
            assert min(hour["available_kw"], hour["export_kw"]) == 2500
            assert min(hour["available_kw"] + hour["recoverable_kw"], hour["export_kw"]) == 2500
            assert any("pre-curtailment" in item.lower() for item in estimate["assumptions"])

    for impaired in (False, True):
        replay_wall = WallClock()
        control = create_app(tmp_path / f"meter-{impaired}.sqlite3", monotonic=replay_wall, platform_enabled=False,
                             replay_fixture=replay_fixture(limit=2500, cap_start=cap_start, impaired=impaired))
        with TestClient(control) as client:
            replay_to(client, replay_wall, 1024)
            assert observations(client, "GRID-01")["grid_export"]["value"] == 2500


def test_export_profile_cannot_borrow_unrelated_inverter_headroom(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "limited.sqlite3", monotonic=wall,
                     replay_fixture=replay_fixture(limit=7650, other=True),
                     platform_transport=httpx.MockTransport(use_manager(decision_reply)), manager_enabled=True)
    with TestClient(app) as client:
        hours = decided(client, wall)["estimate"]["repeating_profile"]
        assert observations(client, "CTRL-01")["state"]["value"] == "Normal"
        assert observations(client, "B04-I01")["ac_power"]["value"] < 60

    def gains(hour):
        cap = min(hour["inverter_kw"], hour["export_kw"], hour["curtailment_kw"])
        return min(cap, hour["available_kw"] + hour["recoverable_kw"]) - min(cap, hour["available_kw"])

    # Independent worked fixture at the hour-three midpoint (tick 724).
    # Each healthy inverter reaches its own 250 kW ceiling. The unrelated
    # derated inverter stays below 250 kW and cannot absorb their excess.
    assert gains(hours[3]) == pytest.approx(50.41, abs=0.1)
    assert gains(hours[0]) == pytest.approx(hours[0]["recoverable_kw"])
    assert gains(hours[14]) == 0


@pytest.mark.parametrize(("cap", "loss_ends_at_transition"), [(35, True), (2500, False)])
def test_curtailment_transition_checks_relative_contributions_in_uncurtailed_units(
    tmp_path, monkeypatch, cap, loss_ends_at_transition,
):
    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = replay_fixture(limit=cap, cap_start=541, loss_end=541 if loss_ends_at_transition else 1100)
    app = create_app(tmp_path / "transition.sqlite3", monotonic=wall, replay_fixture=fixture,
                     platform_transport=httpx.MockTransport(use_manager(decision_reply)), manager_enabled=True)
    with TestClient(app) as client:
        decided(client, wall)
        url = "/api/cases/" + next(case["id"] for case in client.get("/api/cases").json()["cases"]
                                   if case["asset_id"] == "B02-I03")

        def observed_ratio():
            target = observations(client, "B02-I03")["ac_power"]["value"]
            peer = observations(client, "B02-I04")["ac_power"]["value"]
            return target / peer

        replay_to(client, wall, 540)
        assert observed_ratio() == pytest.approx(.626, abs=.002)
        transition = replay_to(client, wall, 541)
        assert observations(client, "GRID-01")["grid_export"]["value"] == cap
        assert observed_ratio() == pytest.approx(1 if loss_ends_at_transition else .626, abs=.003)
        case = client.get(url).json()
        response = client.post(url + "/decisions", json={
            "command_id": "review-curtailed-transition", "run_id": transition["run_id"],
            "replay_version": transition["version"], "case_revision": case["revision"],
        })
        assert response.status_code == 202
        estimate = eventually(lambda: client.get(url).json(), lambda row: len(row["decisions"]) == 2)["decisions"][1]["estimate"]
        service = next(row for row in estimate["comparison"]["options"] if row["id"] == "inverter_cooling_service:B02-I03")
        if loss_ends_at_transition:
            assert "pre_curtailment_baseline" in service["missing_fields"]
            assert service["recoverable_export_kwh"] is None
        else:
            assert service["missing_fields"] == []
            assert len(estimate["repeating_profile"]) == 24
            assert any("Pre-curtailment baseline" in note for note in estimate["assumptions"])
