import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import geocoding, imagery


@pytest.fixture(autouse=True)
def isolated_imagery(monkeypatch):
    """Every test starts with an empty tile cache and no real network."""
    imagery.clear_cache()
    monkeypatch.setattr(imagery, "_transport", None)
    yield
    imagery.clear_cache()


@pytest.fixture
def fake_tile_server(monkeypatch):
    """Install a fake satellite-tile server. Returns the list of requests it got."""

    def install(handler):
        received: list[httpx.Request] = []

        def recording_handler(request: httpx.Request) -> httpx.Response:
            received.append(request)
            return handler(request)

        monkeypatch.setattr(
            imagery, "_transport", httpx.MockTransport(recording_handler)
        )
        return received

    return install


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
