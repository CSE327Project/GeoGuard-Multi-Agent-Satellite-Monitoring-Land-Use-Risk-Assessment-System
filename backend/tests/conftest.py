import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import geocoding


@pytest.fixture(autouse=True)
def isolated_geocoder(monkeypatch):
    """Every test starts with an empty cache, no throttling and no real network."""
    geocoding.clear_cache()
    monkeypatch.setattr(geocoding, "MIN_SECONDS_BETWEEN_REQUESTS", 0.0)
    monkeypatch.setattr(geocoding, "_transport", None)
    yield
    geocoding.clear_cache()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def fake_nominatim(monkeypatch):
    """Install a fake Nominatim. Returns the list of requests it received."""

    def install(handler):
        received: list[httpx.Request] = []

        def recording_handler(request: httpx.Request) -> httpx.Response:
            received.append(request)
            return handler(request)

        monkeypatch.setattr(
            geocoding, "_transport", httpx.MockTransport(recording_handler)
        )
        return received

    return install
