"""The pinned Solar-Farm platform starts for integration tests."""

import httpx


def test_platform_starts_paused_at_fixture_time(vsf_backend):
    health = httpx.get(f"{vsf_backend.url}/health", timeout=5).json()
    assert health["ok"] is True
    assert health["playback"]["paused"] is True
    assert health["playback"]["time"].startswith("2026-11-29T09:45")
