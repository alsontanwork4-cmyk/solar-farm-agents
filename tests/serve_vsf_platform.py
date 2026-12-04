"""Run the pinned platform for one browser test (tests/browser/server.ts).

Prints one JSON line with the platform's URL and credentials file, then serves until SIGTERM or
SIGINT, when it stops the platform and deletes its folder. The tokens stay in that file: the
browser test server reads them, and the browser only ever talks to /api/vsf/*.
"""

import json
import signal
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from tests.vsf_backend import start_vsf_backend


def main() -> None:
    stop = Event()
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: stop.set())
    with TemporaryDirectory(prefix="vsf-e2e-") as folder:
        handle = start_vsf_backend(Path(folder))
        try:
            print(json.dumps({"url": handle.url, "credentials_file": str(handle.credentials_file)}), flush=True)
            stop.wait()
        finally:
            handle.stop()
    sys.stdout.flush()


if __name__ == "__main__":
    main()
