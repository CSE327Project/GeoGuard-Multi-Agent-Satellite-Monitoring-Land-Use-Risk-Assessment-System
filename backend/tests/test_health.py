import pytest


def test_health_ok(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def preflight(client, origin):
    return client.options(
        "/api/search",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:5173",  # Vite, React app
        "http://127.0.0.1:5173",
        "http://localhost:5174",  # Vite, second dev server
        "http://localhost:5500",  # VS Code Live Server, HTML UI
        "http://127.0.0.1:5500",
    ],
)
def test_cors_allows_the_local_uis(client, origin):
    response = preflight(client, origin)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_cors_rejects_other_websites(client):
    response = preflight(client, "https://evil.example.com")

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_extra_origins_can_be_added_from_the_environment(monkeypatch):
    import importlib

    from app import config

    monkeypatch.setenv("CORS_EXTRA_ORIGINS", " http://localhost:3000/ ,http://localhost:5500")
    try:
        importlib.reload(config)
        assert "http://localhost:3000" in config.CORS_ORIGINS
        # Already-default origins are not listed twice.
        assert config.CORS_ORIGINS.count("http://localhost:5500") == 1
    finally:
        monkeypatch.undo()
        importlib.reload(config)
