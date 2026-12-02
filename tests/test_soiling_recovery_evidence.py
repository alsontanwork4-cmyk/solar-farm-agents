from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.replay_fixture import WeatherGap, soiling_demo
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import eventually
from tests.test_platform_diagnosis import scope_proxy
from tests.test_replay import WallClock, clock
from tests.test_soiling_loop import soiling_proxy, start_soiling


def flow(tmp_path, wall, fixture, *, proxy=None):
    return create_app(tmp_path / "evidence.sqlite3", monotonic=wall, replay_fixture=fixture,
                      platform_transport=httpx.MockTransport(proxy or soiling_proxy([])), manager_enabled=True)


def book_service(client, wall):
    _, path, work = start_soiling(client, wall)
    job = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][1]
    current = eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
    due = current["tick"] + (datetime.fromisoformat(job["due_at_farm"])
          - datetime.fromisoformat(current["farm_time"])) // timedelta(minutes=1)
    return path, work, due


def history(client, asset, first, last):
    response = client.get("/api/scenarios/healthy-day/history", params={
        "asset_ids": asset, "from_tick": first, "through_tick": last,
    })
    assert response.status_code == 200, response.text
    return response.json()["frames"]


def test_missing_east_poa_excludes_west_fallback_from_scoped_cleaning_verdict(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = soiling_demo(power_noise=0, weather_gaps=(
        WeatherGap(channel="poa_east", start_tick=916, end_tick=917, quality="missing"),
    ))
    with TestClient(flow(tmp_path, wall, fixture)) as client:
        path, _, _ = book_service(client, wall)
        wall.seconds += 1050 - clock(client)["tick"]
        result = eventually(lambda: client.get(path).json(), lambda view: view["stage"] == "resolved", seconds=20)
        data, = result["recovery"]
        samples = data["verdict"]["window"]["post_evidence"]
        source = next(x for x in data["contract"]["sources"] if x["kind"] == "follow_up")
        assert source["poa_reference_id"] == "poa_east"
        earlier, missing, later = history(client, "WX-01", 915, 917)
        weather = {row["channel"]: row for row in missing["observations"]}
        sample = next(row for row in samples if row["sample"]["farm_time"] == missing["farm_time"])
        assert weather["poa_east"]["quality"] == "missing"
        west = weather["poa_west"]
        assert sample["sample"]["poa_wm2"] == west["value"] == 674.177116
        assert sample["sample"]["poa_reference_id"] == "poa_west"
        assert sample["sample"]["poa_origin"] == {
            "observation_id": west["id"], "source_id": west["source_id"], "provenance": west["provenance"],
            "quality": west["quality"], "observed_at_farm": west["observed_at_farm"],
        }
        assert sample["sample"]["expected"] is None and sample["pi"] is None
        assert "poa_reference_mismatch" in sample["reasons"]
        accepted = [row["sample"] for row in samples if row["pi"] is not None]
        assert len(accepted) == 15 and all(row["poa_reference_id"] == "poa_east" for row in accepted)
        for frame in (earlier, later):
            observed_east = next(row for row in frame["observations"] if row["channel"] == "poa_east")
            match = next(row for row in accepted if row["farm_time"] == frame["farm_time"])
            assert match["poa_wm2"] == observed_east["value"]
            assert match["poa_origin"]["observation_id"] == observed_east["id"]
        assert accepted[-1]["farm_time"].endswith("16:39:00+08:00")


def test_pre_effect_rebound_prevents_attribution_and_closure(tmp_path, monkeypatch):
    import json

    from tests.test_manager_decisions import decision_reply
    from tests.test_platform_diagnosis import answer_response, tool_response
    from tests.test_replay import observations
    from tests.test_soiling_loop import output_json

    scope_proxy(monkeypatch)
    wall = WallClock()
    initial = soiling_demo(power_noise=0, cleaning_effect="ineffective")
    fixture = initial.model_copy(update={
        "string_windows": tuple(window.model_copy(update={"end_tick": 570}) for window in initial.string_windows)
    })
    respond = soiling_proxy([], verdict="inconclusive")

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("FARM MANAGER DECISION"):
            checkpoint = json.loads(body["input"][0]["content"])
            if "verification" in checkpoint:
                if output_json(body) is None:
                    return tool_response(51, "compare_action_options")
                return answer_response(52, decision_reply(body, "close", evidence_ids=checkpoint["verification"]["evidence_ids"],
                                                          rationale="A positive original-baseline comparison should close this case."))
        return await respond(request)

    with TestClient(flow(tmp_path, wall, fixture, proxy=proxy)) as client:
        path, work, due = book_service(client, wall)
        replay_to(client, wall, 569)
        assert observations(client, "B02")["inverter_ac_total"]["value"] < 1090
        replay_to(client, wall, 570)
        assert observations(client, "B02")["inverter_ac_total"]["value"] > 1469
        assert observations(client, "CTRL-01")["state"]["value"] == "Normal"
        assert work()["jobs"][-1]["status"] == "attending"
        replay_to(client, wall, due)
        assert work()["jobs"][-1]["service_comparison"]["physical_dc_delta_kw"] == 0
        assert work()["jobs"][-1]["service_comparison"]["delivered_export_delta_kw"] == 0
        wall.seconds += 1050 - clock(client)["tick"]
        result = eventually(lambda: client.get(path).json(), lambda view: view["recovery"][0]["verdict"] is not None,
                            seconds=20)
        record, = result["recovery"]
        assert record["verdict"]["window"]["status"] == "inconclusive"
        assert record["verdict"]["window"]["calculation"]["restored_fraction"] > .9
        assert record["pre_effect"]["material_rebound"]
        support = record["pre_effect"]["support_sample_ids"]
        assert len(support) >= 10
        minute, = history(client, "B02", 570, 570)
        observed = next(row for row in record["pre_effect"]["evidence"] if row["sample"]["farm_time"] == minute["farm_time"])
        total = next(r["value"] for r in minute["observations"] if r["channel"] == "inverter_ac_total")
        assert observed["sample"]["measured"] == pytest.approx(total, abs=4e-6)
        assert all(row["sample"]["farm_time"] < record["service"]["returned_to_service_at"]
                   for row in record["pre_effect"]["evidence"])
        denied = eventually(lambda: client.get(path).json(), lambda view: any(
            (task["last_outcome"] or {}).get("code") == "closure_held" for task in view["tasks"]))
        assert denied["stage"] == "decision_ready" and len(denied["decisions"]) == 2
        assert denied["recovery"][0]["interpretation"]["finding"] == "pre_effect_rebound"
        assert "before the cleaning effect" in next(task["last_outcome"]["detail"] for task in denied["tasks"]
                                                       if (task["last_outcome"] or {}).get("code") == "closure_held")
        assert work()["incurred_case_usd"] == 1080
