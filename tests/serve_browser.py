import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from backend.api import create_app

if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        app = create_app(Path(directory) / "farm.sqlite3")
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SOLAR_E2E_PORT", "5187")), log_level="warning", timeout_graceful_shutdown=1)
