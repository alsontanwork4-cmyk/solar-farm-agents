from pathlib import Path
from typing import Literal

from .contracts import ObservationFrame, ReplayHistory
from .replay import ReplayConflict, read_clock, site_for_replay
from .replay_measurements import (
    CALIBRATION_ID, MinuteSamples, calibration_arrival, calibration_model, replay_model,
)
from .seed import FARM_ID, METER_ID, WEATHER_ID
from .solar_day import SUNSET, solar_time
from .storage import connect

HistoryDataset = Literal["run", "calibration"]


class HistoryAssetNotFound(Exception):
    pass


def read_history(
    path: Path, dataset: HistoryDataset, asset_ids: list[str] | None, run_id: str | None,
    from_tick: int | None, through_tick: int | None, limit: int,
) -> ReplayHistory:
    if asset_ids is None:
        asset_ids = [FARM_ID, METER_ID, WEATHER_ID]

    with connect(path) as db:
        db.execute("BEGIN")
        for asset_id in asset_ids:
            if db.execute("SELECT 1 FROM assets WHERE id = ?", (asset_id,)).fetchone() is None:
                raise HistoryAssetNotFound(f"Unknown asset {asset_id}")

        site = site_for_replay(db)
        model = replay_model(db, site)
        if dataset == "calibration":
            model = calibration_model(model)
            dataset_id = CALIBRATION_ID
            last_tick = SUNSET

            def arrival_at(tick):
                return calibration_arrival(model, tick)
        else:
            clock = read_clock(db, site)
            if run_id is not None and clock.run_id != run_id:
                raise ReplayConflict("The replay changed. Refresh its clock and try again.")
            dataset_id = clock.run_id
            last_tick = clock.tick
            # A stale value can refer to a minute before the requested chart window.
            arrivals = dict(db.execute("SELECT tick, arrived_at FROM replay_ticks WHERE run_id = ?", (dataset_id,)))
            arrival_at = arrivals.__getitem__

        if through_tick is not None:
            last_tick = min(last_tick, through_tick)
        first_tick = max(model.start_tick, last_tick - limit + 1 if from_tick is None else from_tick)
        frames = []
        for tick in range(first_tick, min(last_tick + 1, first_tick + limit)):
            samples = MinuteSamples(db, model, tick, arrival_at)
            frames.append(ObservationFrame(
                tick=tick, farm_time=samples.farm_time, solar_time=solar_time(tick),
                observations=[reading for asset_id in asset_ids for reading in samples.read(asset_id)],
            ))
        return ReplayHistory(dataset=dataset, dataset_id=dataset_id, frames=frames)
