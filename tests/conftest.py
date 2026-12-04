import pytest

pytest_plugins = ["tests.vsf_backend"]


@pytest.fixture(autouse=True)
def controlled_provider(monkeypatch):
    """Opt in to Platform dispatch with an explicit transport in backend tests."""
    monkeypatch.setenv("SOLAR_PLATFORM_AUTODISPATCH", "0")
    monkeypatch.setenv("SOLAR_MANAGER_AUTODISPATCH", "0")
    # Existing wall-clock fixtures prescribe exact elapsed seconds and checkpoints.
    monkeypatch.setenv("SOLAR_REPLAY_MODE", "interactive")
