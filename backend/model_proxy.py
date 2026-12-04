"""Where agent model calls go: the local CLI Proxy, read from the environment or the git-ignored .env."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values


@dataclass(frozen=True, repr=False)
class ProxySettings:
    base_url: str
    key: str

    @classmethod
    def load(cls):
        local = dotenv_values(Path(__file__).resolve().parents[1] / ".env", interpolate=False)
        url = os.environ.get("OPENAI_BASE_URL") or local.get("OPENAI_BASE_URL") or ""
        key = os.environ.get("OPENAI_API_KEY") or local.get("OPENAI_API_KEY")
        try:
            parsed = urlsplit(url)
        except ValueError:
            return None
        if (key and parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
                and not (parsed.username or parsed.password or parsed.query or parsed.fragment)
                and parsed.path.rstrip("/") == "/v1"):
            return cls(url, key)
        return None
