import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from backend.api import create_app
from backend.replay_fixture import CloudWindow, InverterWindow, ReplayFixture

if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        transport = None
        if os.environ.get("SOLAR_LIVE_VISION") != "1":
            from tests.test_field_ops import held_proxy

            os.environ["OPENAI_API_KEY"] = "browser-test-proxy-key"
            os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:8317/v1"
            transport = held_proxy()
        fixture = None
        if os.environ.get("SOLAR_E2E_CASES") == "1":
            fixture = ReplayFixture(
                clouds=False, weather_gaps=(),
                inverter_windows=(InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=543, output_fraction=0.65),),
                cloud_windows=(CloudWindow(start_tick=516, end_tick=542, poa_fraction=0.67),),
            )
        app = create_app(Path(directory) / "farm.sqlite3", vision_transport=transport, replay_fixture=fixture)
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SOLAR_E2E_PORT", "5187")), log_level="warning", timeout_graceful_shutdown=1)
