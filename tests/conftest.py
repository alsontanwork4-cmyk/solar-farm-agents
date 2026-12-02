import pytest


@pytest.fixture(autouse=True)
def controlled_provider(monkeypatch):
    """Opt in to Platform dispatch with an explicit transport in backend tests."""
    monkeypatch.setenv("SOLAR_PLATFORM_AUTODISPATCH", "0")
