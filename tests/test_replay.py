from time import monotonic, sleep

from fastapi.testclient import TestClient

from backend.api import create_app

SCENARIO = "/api/scenarios/healthy-day"
SNAPSHOT = "/api/farm/snapshot"


class WallClock:
    seconds = 0.0

    def __call__(self):
        return self.seconds


def clock(client):
    response = client.get(SNAPSHOT)
    assert response.status_code == 200
    return response.json()["replay"]


def command(client, action, current, *, persona="alice"):
    return client.post(f"{SCENARIO}/{action}", params={"demo_persona_id": persona}, json={
        "run_id": current["run_id"], "version": current["version"],
    })


# The server simulates every farm minute it skips, so a long jump needs time in proportion to its length.
# A 2,920-minute jump took 5.3 s on a developer Mac; CI runners are about twice as slow.
SECONDS_PER_SKIPPED_TICK = 0.02


def wait_for_tick(client, tick, seconds=6.0):
    deadline = monotonic() + seconds
    while True:
        current = clock(client)
        if current["tick"] == tick:
            return current
        if monotonic() > deadline:
            raise AssertionError(f"Expected tick {tick}, last clock state was {current}")
        sleep(0.05)


def test_start_advances_one_farm_minute_per_wall_second(tmp_path):
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall)) as client:
        ready = clock(client)
        assert ready["state"] == "ready"
        assert ready["tick"] == 510
        assert ready["solar_time"] == "08:30"
        assert ready["farm_time"] == "2026-12-02T09:43:00+08:00"
        assert ready["farm_seconds_per_wall_second"] == 60
        assert command(client, "start", ready, persona="bob").status_code == 403
        started = command(client, "start", ready)
        assert started.status_code == 200
        assert started.json()["state"] == "running"
        assert clock(client)["tick"] == 510
        wall.seconds += 2
        running = wait_for_tick(client, 512)
        assert running["state"] == "running"
        assert running["solar_time"] == "08:32"
        assert running["run_id"] == ready["run_id"]


def observations(client, asset_id):
    response = client.get(SNAPSHOT, params={"asset_id": asset_id})
    assert response.status_code == 200
    return {sample["channel"]: sample for sample in response.json()["observations"]}


def test_grid_and_inverters_integrate_a_clipped_minute(tmp_path):
    from backend.replay_fixture import ReplayFixture

    wall = WallClock()
    fixture = ReplayFixture(clouds=False, power_noise=0)
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        ready = clock(client)
        assert observations(client, "GRID-01")["energy"]["value"] == 0
        assert command(client, "start", ready).status_code == 200
        wall.seconds = 240  # 08:30 to 12:30 inclusive of 240 completed intervals
        wait_for_tick(client, 750)

        inverter = observations(client, "B02-I03")
        assert inverter["ac_power"]["value"] == 250
        assert inverter["dc_power"]["value"] == 255.102041
        assert inverter["state"]["value"] == "Clipping"
        assert inverter["alarm"]["value"] == "None reported"
        meter = observations(client, "GRID-01")
        assert meter["grid_export"]["value"] == 7828  # 8 MW less 2% collection and 12 kW auxiliary load.
        interval = meter["interval_energy"]
        assert interval["value"] == 130.466667  # Hand-worked 7,828 kW for one minute.
        assert interval["unit"] == "kWh"
        assert interval["interval_start_farm"] == "2026-12-02T13:42:00+08:00"
        assert interval["observed_at_farm"] == "2026-12-02T13:43:00+08:00"
        assert interval["arrived_at"]


def test_weather_keeps_independent_references_and_unavailable_samples(tmp_path):
    from backend.replay_fixture import IrradianceReference, ReplayFixture

    fixture = ReplayFixture(
        clouds=False,
        poa_east=IrradianceReference(bias=0.10, noise=0),
        poa_west=IrradianceReference(bias=-0.05, noise=0),
    )
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        ready = clock(client)
        assert command(client, "start", ready).status_code == 200
        wall.seconds = 4
        wait_for_tick(client, 514)
        missing = observations(client, "WX-01")
        assert missing["wind"]["quality"] == "missing"
        assert missing["wind"]["value"] is None
        assert missing["wind"]["observed_at_farm"] is None
        assert missing["wind"]["scheduled_at_farm"] == "2026-12-02T09:47:00+08:00"
        assert missing["rain"]["value"] == 0
        assert missing["rain"]["quality"] == "good"

        wall.seconds = 5
        wait_for_tick(client, 515)
        last = observations(client, "WX-01")["poa_west"]
        wall.seconds = 7
        wait_for_tick(client, 517)
        held = observations(client, "WX-01")
        assert held["poa_west"]["quality"] == "stale"
        assert held["poa_west"]["value"] == last["value"]
        assert held["poa_west"]["arrived_at"] == last["arrived_at"]
        assert held["poa_west"]["observed_at_farm"] == last["observed_at_farm"]
        assert held["poa_east"]["quality"] == "good"
        assert held["poa_east"]["observed_at_farm"] == held["poa_west"]["scheduled_at_farm"]

        wall.seconds = 240
        wait_for_tick(client, 750)
        noon = observations(client, "WX-01")
        assert noon["poa_east"]["value"] == 990
        assert noon["poa_west"]["value"] == 855
        assert 830 < noon["ghi"]["value"] < 880  # Tilted south geometry raises POA above horizontal.
        assert noon["module_temperature"]["value"] > noon["ambient_temperature"]["value"]


def test_module_follows_live_mppt_operating_point_without_a_module_sensor(tmp_path):
    from backend.replay_fixture import ReplayFixture

    wall = WallClock()
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=ReplayFixture(clouds=False, power_noise=0),
    )) as client:
        ready = clock(client)
        morning = observations(client, "B02-I03-M04-S01-P01")
        assert morning["module_power"]["quality"] == "not_instrumented"
        assert morning["mppt_current"]["asset_id"] == "B02-I03-M04"
        assert morning["mppt_current"]["observed_at_farm"] == ready["farm_time"]
        assert command(client, "start", ready).status_code == 200
        wall.seconds = 240
        wait_for_tick(client, 750)
        noon = observations(client, "B02-I03-M04-S01-P01")
        amps, volts = noon["mppt_current"]["value"], noon["mppt_voltage"]["value"]
        assert 630 < volts < 660
        assert noon["mppt_current"]["value"] > morning["mppt_current"]["value"]
        # Each of the ten equal canonical MPPTs delivers ~25.51 kW DC during clipping.
        assert abs(amps * volts / 1000 - 25.510204) < 0.00001


def test_preloaded_calibration_is_an_independent_one_minute_archive(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        ready = clock(client)
        response = client.get(f"{SCENARIO}/history", params={
            "dataset": "calibration", "from_tick": 749, "limit": 2, "asset_ids": ["WX-01", "GRID-01"],
        })
        assert response.status_code == 200
        history = response.json()
        assert history["dataset"] == "calibration"
        assert history["dataset_id"] != ready["run_id"]
        assert [frame["tick"] for frame in history["frames"]] == [749, 750]
        before, noon = history["frames"]
        assert before["solar_time"] == "12:29"
        assert noon["farm_time"] == "2026-12-01T13:43:00+08:00"
        rows = {sample["channel"]: sample for sample in noon["observations"]}
        assert rows["grid_export"]["value"] > 7400
        assert rows["interval_energy"]["interval_start_farm"] == before["farm_time"]
        assert rows["poa_east"]["value"] != rows["poa_west"]["value"]
        assert all(row["quality"] == "good" for row in rows.values())
        assert clock(client) == ready
        assert set(history) == {"dataset", "dataset_id", "frames"}


def test_curtailment_applies_at_export_and_midnight_measures_zero(tmp_path):
    from backend.replay_fixture import ReplayFixture

    wall = WallClock()
    fixture = ReplayFixture(clouds=False, power_noise=0)
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture)) as client:
        ready = clock(client)
        assert command(client, "start", ready).status_code == 200
        wall.seconds = 285
        running = wait_for_tick(client, 795)  # Curtailed from 13:15 solar time.
        controller = observations(client, "CTRL-01")
        assert controller["state"]["value"] == "Curtailing"
        assert controller["export_limit"]["value"] == 5400
        farm = observations(client, "FARM-01")
        assert farm["grid_export"]["value"] == 5400
        assert farm["inverter_ac_total"]["value"] == 5522.44898  # (5,400 + 12) / 0.98.
        assert farm["interval_energy"]["value"] == 90
        inverter = observations(client, "B02-I03")
        assert inverter["state"]["value"] == "Curtailed"
        assert inverter["ac_power"]["value"] < 180

        wall.seconds = 650
        wait_for_tick(client, 1160)
        at_night = observations(client, "GRID-01")
        assert at_night["grid_export"]["value"] == 0
        assert at_night["grid_export"]["quality"] == "good"
        assert at_night["interval_energy"]["value"] == 0
        assert at_night["energy"]["value"] > farm["energy"]["value"]
        assert observations(client, "WX-01")["poa_east"]["value"] == 0
        assert observations(client, "WX-01")["ghi"]["value"] == 0
        assert observations(client, "B02-I03")["state"]["value"] == "Standby"

        wall.seconds = 930
        midnight = wait_for_tick(client, 1440)
        assert midnight["state"] == "running"
        assert midnight["version"] == running["version"]
        meter = observations(client, "GRID-01")
        assert meter["energy"]["value"] == at_night["energy"]["value"]
        assert meter["interval_energy"]["value"] == 0


def test_pause_and_restart_discard_wall_time_and_fence_old_commands(tmp_path):
    path = tmp_path / "farm.sqlite3"
    wall = WallClock()
    with TestClient(create_app(path, monotonic=wall)) as client:
        ready = clock(client)
        assert command(client, "pause", ready).status_code == 409
        started = command(client, "start", ready).json()
        assert command(client, "pause", ready).status_code == 409
        wall.seconds = 3
        before_pause = wait_for_tick(client, 513)
        assert before_pause["version"] == started["version"]
        paused = command(client, "pause", before_pause).json()
        wall.seconds = 100
        sleep(0.2)
        assert clock(client) == paused
        resumed = command(client, "resume", paused).json()
        assert resumed["state"] == "running"
        assert resumed["tick"] == 513
        wall.seconds = 101
        persisted = wait_for_tick(client, 514)
        saved_meter = observations(client, "GRID-01")

    wall.seconds = 10_000
    with TestClient(create_app(path, monotonic=wall)) as client:
        recovered = clock(client)
        assert recovered["run_id"] == ready["run_id"]
        assert recovered["context_epoch"] == ready["context_epoch"]
        assert recovered["state"] == "paused"
        assert recovered["tick"] == persisted["tick"]
        assert observations(client, "GRID-01") == saved_meter
        assert command(client, "reset", persisted).status_code == 409
        assert command(client, "resume", recovered).status_code == 200
        assert clock(client)["tick"] == 514
        wall.seconds += 1
        current = wait_for_tick(client, 515)
        reset = command(client, "reset", current).json()
        assert reset["tick"] == 510
        assert reset["state"] == "ready"
        assert reset["run_id"] != current["run_id"]
        assert reset["context_epoch"] == current["context_epoch"] + 1
        assert observations(client, "GRID-01")["energy"]["value"] == 0
        assert command(client, "start", {**reset, "run_id": current["run_id"]}).status_code == 409
        assert client.get(f"{SCENARIO}/history", params={"run_id": current["run_id"]}).status_code == 409


def test_seeded_replay_reproduces_public_observations_and_energy(tmp_path):
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall)) as client:
        def replay_window(ready):
            assert command(client, "start", ready).status_code == 200
            wall.seconds += 300
            running = wait_for_tick(client, 810)
            assert command(client, "pause", running).status_code == 200
            history = []
            for start, limit in ((510, 10), (745, 66)):
                response = client.get(f"{SCENARIO}/history", params={
                    "run_id": ready["run_id"], "from_tick": start, "limit": limit,
                    "asset_ids": ["FARM-01", "GRID-01", "WX-01", "B02-I03"],
                })
                assert response.status_code == 200
                assert response.json()["dataset_id"] == ready["run_id"]
                for frame in response.json()["frames"]:
                    for sample in frame["observations"]:
                        # Arrival is the wall timestamp of this run's committed minute.
                        sample.pop("arrived_at")
                    history.append(frame)
            return history

        first = replay_window(clock(client))
        assert len(first) == 76
        reset = command(client, "reset", clock(client)).json()
        assert replay_window(reset) == first
        noon = next(frame for frame in first if frame["tick"] == 750)
        rows = {sample["channel"]: sample["value"] for sample in noon["observations"]
                if sample["asset_id"] in ("FARM-01", "GRID-01")}
        # The independent meter differs from an exact transform of noisy inverter telemetry.
        assert abs(rows["grid_export"] - (0.98 * rows["inverter_ac_total"] - 12)) > 0.1
        assert rows["energy"] > 10_000
        assert rows["interval_energy"] > 120
        assert set(noon) == {"tick", "farm_time", "solar_time", "observations"}
        assert not {"seed", "health", "transmission", "ground_truth"} & set(clock(client))
