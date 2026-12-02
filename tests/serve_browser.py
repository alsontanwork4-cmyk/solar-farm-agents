import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from backend.api import create_app

if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        transport = None
        if os.environ.get("SOLAR_LIVE_VISION") != "1":
            from tests.test_field_ops import held_proxy

            os.environ["OPENAI_API_KEY"] = "browser-test-proxy-key"
            os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:8317/v1"
            transport = held_proxy()
        app = create_app(Path(directory) / "farm.sqlite3", vision_transport=transport)
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SOLAR_E2E_PORT", "5187")), log_level="warning", timeout_graceful_shutdown=1)
