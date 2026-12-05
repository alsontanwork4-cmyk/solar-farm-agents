"""Where agent model calls may go: the local CLI Proxy, or OpenAI's own API with an API key."""

import pytest

from backend.model_proxy import ProxySettings
from backend.platform_config import PlatformLimits


@pytest.fixture
def env(monkeypatch, tmp_path):
    # An empty .env, so only the variables a test sets count.
    monkeypatch.setattr("backend.model_proxy.ENV_FILE", tmp_path / ".env")
    for name in ("OPENAI_BASE_URL", "OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_SERVICE_TIER"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_the_local_cli_proxy_is_still_accepted(env):
    env.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    env.setenv("OPENAI_API_KEY", "local-key")
    proxy = ProxySettings.load()
    assert proxy is not None and proxy.base_url == "http://127.0.0.1:8317/v1"


def test_openai_api_with_an_api_key_is_accepted(env):
    env.setenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    env.setenv("OPENAI_API_KEY", "sk-test")
    proxy = ProxySettings.load()
    assert proxy is not None and proxy.base_url == "https://api.openai.com/v1" and proxy.key == "sk-test"


@pytest.mark.parametrize("url", [
    "http://api.openai.com/v1",            # the key would travel in clear text
    "https://api.openai.com.evil.example/v1",
    "https://example.com/v1",
    "https://user:pass@api.openai.com/v1",
    "https://api.openai.com/v1?x=1",
    "https://api.openai.com/v2",
    "https://api.openai.com:99999/v1",     # not a port
])
def test_other_remote_addresses_are_refused(env, url):
    env.setenv("OPENAI_BASE_URL", url)
    env.setenv("OPENAI_API_KEY", "sk-test")
    assert ProxySettings.load() is None


def test_the_model_and_service_tier_follow_the_env_file(env, tmp_path):
    (tmp_path / ".env").write_text("OPENAI_MODEL=gpt-test\nOPENAI_SERVICE_TIER=auto\n")
    limits = PlatformLimits.configured()
    assert (limits.model, limits.tier) == ("gpt-test", "auto")


def test_without_overrides_the_proxy_model_and_tier_stay(env):
    limits = PlatformLimits.configured()
    assert (limits.model, limits.tier) == ("gpt-6.2-sol", "fast")
