import sqlite3
from contextlib import closing

from fastapi.testclient import TestClient

from backend.api import create_app


def test_canonical_farm_exposes_electrical_and_physical_topology(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        def snapshot(asset_id=None):
            params = {"demo_persona_id": "alice"}
            if asset_id:
                params["asset_id"] = asset_id
            response = client.get("/api/farm/snapshot", params=params)
            assert response.status_code == 200
            return response.json()

        farm = snapshot()
        assert farm["asset"]["id"] == "FARM-01"
        assert farm["revision"] == 1
        assert farm["capacity"] == {"dc_kw": 9984, "ac_kw": 8000, "mount": "fixed_tilt"}
        assert farm["site"] == {
            "latitude_deg": 2.93, "longitude_deg": 101.64,
            "tilt_deg": 12, "azimuth_deg": 180, "timezone": "Asia/Kuala_Lumpur",
        }
        assert farm["counts"] == {
            "block": 4, "inverter": 32, "mppt": 320, "string": 640, "module": 16640,
        }
        assert [(resource["id"], resource["kind"]) for resource in farm["resources"]] == [
            ("DRONE-01", "drone"), ("CREW-01", "crew"),
        ]
        assert {asset["id"] for asset in farm["children"] if asset["kind"] == "block"} == {
            "B01", "B02", "B03", "B04",
        }
        assert farm["export_meter_id"] == "GRID-01"
        assert snapshot("GRID-01")["asset"]["parent_id"] == "FARM-01"
        for asset_id, child_kind, count in [
            ("B02", "inverter", 8), ("B02-I03", "mppt", 10),
            ("B02-I03-M04", "string", 2), ("B02-I03-M04-S01", "module", 26),
        ]:
            children = snapshot(asset_id)["children"]
            assert len(children) == count
            assert all(child["parent_id"] == asset_id and child["kind"] == child_kind for child in children)

        first = snapshot("B02-I03-M04-S01-P01")
        assert [asset["id"] for asset in first["ancestry"]] == [
            "FARM-01", "B02", "B02-I03", "B02-I03-M04", "B02-I03-M04-S01",
        ]
        assert first["asset"]["parent_id"] == "B02-I03-M04-S01"
        assert first["asset"]["dc_kw"] == 0.6
        second = snapshot("B02-I03-M04-S02-P01")["asset"]
        assert first["asset"]["position"]["row_id"] == second["position"]["row_id"]
        assert first["asset"]["position"]["x"] != second["position"]["x"]


def test_demo_personas_restrict_sources_and_keep_module_evidence_at_observed_scope(tmp_path, monkeypatch):
    marker = "test-provider-credential-should-never-leave-backend"
    monkeypatch.setenv("OPENAI_API_KEY", marker)
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        bootstrap = client.get("/api/bootstrap", params={"demo_persona_id": "bob"})
        assert bootstrap.status_code == 200
        assert marker not in bootstrap.text
        demo = bootstrap.json()
        assert demo["workspace"]["id"] == "solar-demo"
        assert {p["label"] for p in demo["personas"]} == {"Operator Alice", "Engineer Bob"}
        assert demo["selected"] == {"id": "bob", "label": "Engineer Bob", "role": "engineer"}
        assert demo["scope"] == {
            "task_id": "farm-inspection", "source_ids": ["farm-topology", "operations-group", "synthetic-telemetry"],
        }
        assert demo["execution"] == "inactive"
        assert [role["id"] for role in demo["roles"]] == [
            "farm_manager", "platform_engineer", "field_ops_manager",
        ]

        response = client.get("/api/farm/snapshot", params={
            "asset_id": "B02-I03-M04-S01-P01", "demo_persona_id": "bob", "role": "operator",
        })
        assert response.status_code == 200
        assert marker not in response.text
        data = response.json()
        assert data["resources"] == []
        assert data["asset"]["id"] == "B02-I03-M04-S01-P01"

        current = next(m for m in data["observations"] if m["channel"] == "mppt_current")
        assert current["asset_id"] == "B02-I03-M04"
        assert 15 < current["value"] < 25
        assert current["unit"] == "A"
        assert current["provenance"] == "synthetic"
        assert current["source_id"] == "synthetic-telemetry"
        assert current["observed_at_farm"] == data["replay"]["farm_time"]
        assert current["arrived_at"].endswith("Z")

        module_power = next(m for m in data["observations"] if m["channel"] == "module_power")
        assert module_power["asset_id"] == "B02-I03-M04-S01-P01"
        assert module_power["value"] is None
        assert module_power["quality"] == "not_instrumented"
        assert module_power["observed_at_farm"] is None
        assert all(m["value"] is None for m in data["observations"] if m["asset_id"] == data["asset"]["id"])

        weather = client.get("/api/farm/snapshot", params={
            "asset_id": "WX-01", "demo_persona_id": "bob",
        }).json()
        channels = {m["channel"]: m for m in weather["observations"]}
        assert all(300 < channels[name]["value"] < 550 for name in ("poa_east", "poa_west", "ghi"))
        assert channels["poa_east"]["unit"] == "W/m²"
        assert channels["rain"]["value"] == 0
        assert channels["rain"]["quality"] == "good"
        assert channels["wind"]["value"] > 0
        assert channels["wind"]["quality"] == "good"

        assert client.get("/api/bootstrap", params={"demo_persona_id": "farm_manager"}).status_code == 403
        assert client.get("/api/farm/snapshot", params={"demo_persona_id": "unknown"}).status_code == 403


def test_bootstrap_upgrades_pre_fix_agent_ids_in_an_existing_workspace(tmp_path):
    path = tmp_path / "farm.sqlite3"
    snapshot_url = "/api/farm/snapshot?asset_id=B02-I03-M04-S01-P01"
    with TestClient(create_app(path)) as client:
        expected = client.get("/api/bootstrap").json()
        existing_snapshot = client.get(snapshot_url).json()

    # Recreate the role rows written by SOL-01 before the ID contract fix.
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE agent_roles SET id = replace(id, '_', '-')")
        db.execute("UPDATE agent_roles SET label = 'Demo Platform Engineer' WHERE id = 'platform-engineer'")

    expected["roles"] = [
        {"id": "farm_manager", "label": "Farm Manager"},
        {"id": "platform_engineer", "label": "Demo Platform Engineer"},
        {"id": "field_ops_manager", "label": "Field Ops Manager"},
    ]
    expected["conversations"][0]["members"][3]["label"] = "Demo Platform Engineer"
    platform_dm = next(item for item in expected["conversations"] if item["id"] == "dm-alice-platform_engineer")
    platform_dm["label"] = "Demo Platform Engineer DM"
    platform_dm["members"][1]["label"] = "Demo Platform Engineer"
    # Each restart fences interrupted replay work, which advances the revision and event cursor.
    restart_fenced = ("revision", "event_cursor")
    previous = expected
    for _ in range(2):
        with TestClient(create_app(path)) as client:
            bootstrap = client.get("/api/bootstrap")
            assert bootstrap.status_code == 200
            body = bootstrap.json()
            assert {key: value for key, value in body.items() if key not in restart_fenced} == {
                key: value for key, value in expected.items() if key not in restart_fenced
            }
            assert all(body[key] > previous[key] for key in restart_fenced)
            previous = body

            snapshot = client.get(snapshot_url).json()
            replay = snapshot.pop("replay")
            assert replay["state"] == "paused" and replay["restart_pending"] is True
            assert replay["version"] > existing_snapshot["replay"]["version"]
            restart_replay_fields = {"state", "restart_pending", "version"}
            assert {key: value for key, value in replay.items() if key not in restart_replay_fields} == {
                key: value for key, value in existing_snapshot["replay"].items() if key not in restart_replay_fields
            }
            assert snapshot["revision"] > existing_snapshot["revision"]
            assert {key: value for key, value in snapshot.items() if key != "revision"} == {
                key: value for key, value in existing_snapshot.items() if key not in ("revision", "replay")
            }
