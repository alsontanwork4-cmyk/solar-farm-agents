"""Guards that keep removed v1 simulator artifacts from coming back."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        yield client


def test_recorded_runs_route_is_gone(client):
    assert client.get("/api/recorded-runs").status_code == 404


def test_no_evaluation_package():
    assert not Path("evaluation").exists()

