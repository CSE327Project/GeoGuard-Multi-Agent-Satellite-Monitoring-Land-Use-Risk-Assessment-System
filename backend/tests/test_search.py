import httpx

DHAKA = {
    "lat": "23.7644025",
    "lon": "90.389015",
    "display_name": "Dhaka, Dhaka District, Dhaka Division, Bangladesh",
    "type": "administrative",
    "boundingbox": ["23.6", "23.9", "90.3", "90.5"],
}


def respond_with(payload, status=200):
    return lambda request: httpx.Response(status, json=payload)


def test_search_returns_parsed_places(client, fake_nominatim):
    requests = fake_nominatim(respond_with([DHAKA]))

    response = client.get("/api/search", params={"q": "Dhaka"})

    assert response.status_code == 200
    assert response.json() == {
        "query": "Dhaka",
        "results": [
            {
                "name": "Dhaka, Dhaka District, Dhaka Division, Bangladesh",
                "lat": 23.7644025,
                "lon": 90.389015,
                "kind": "administrative",
                "bounding_box": [23.6, 23.9, 90.3, 90.5],
            }
        ],
    }
    # Nominatim's policy needs an identifying User-Agent on every request.
    assert len(requests) == 1
    assert requests[0].headers["user-agent"]
    assert requests[0].url.params["q"] == "Dhaka"
    assert requests[0].url.params["limit"] == "5"


def test_search_trims_the_query(client, fake_nominatim):
    requests = fake_nominatim(respond_with([DHAKA]))

    response = client.get("/api/search", params={"q": "  Dhaka  "})

    assert response.json()["query"] == "Dhaka"
    assert requests[0].url.params["q"] == "Dhaka"


def test_search_passes_limit_through(client, fake_nominatim):
    requests = fake_nominatim(respond_with([DHAKA]))

    client.get("/api/search", params={"q": "Dhaka", "limit": 3})

    assert requests[0].url.params["limit"] == "3"


def test_search_with_no_matches_is_an_empty_list_not_an_error(client, fake_nominatim):
    fake_nominatim(respond_with([]))

    response = client.get("/api/search", params={"q": "zzzzzzzz"})

    assert response.status_code == 200
    assert response.json()["results"] == []


def test_search_skips_malformed_results(client, fake_nominatim):
    bad_items = [
        {"lat": "abc", "lon": "90", "display_name": "Bad latitude"},
        {"lat": "95", "lon": "90", "display_name": "Latitude out of range"},
        {"lat": "10", "lon": "20"},
        "not an object",
    ]
    fake_nominatim(respond_with(bad_items + [DHAKA]))

    response = client.get("/api/search", params={"q": "Dhaka"})

    names = [place["name"] for place in response.json()["results"]]
    assert names == [DHAKA["display_name"]]


def test_search_ignores_a_broken_bounding_box(client, fake_nominatim):
    item = {**DHAKA, "boundingbox": ["x", "y"]}
    fake_nominatim(respond_with([item]))

    response = client.get("/api/search", params={"q": "Dhaka"})

    assert response.json()["results"][0]["bounding_box"] is None


def test_search_requires_q(client):
    response = client.get("/api/search")

    assert response.status_code == 422
    assert "q" in response.json()["error"]


def test_search_rejects_a_too_short_query(client):
    response = client.get("/api/search", params={"q": " a "})

    assert response.status_code == 422
    assert response.json() == {
        "error": "Enter at least 2 characters to search for a place."
    }


def test_search_rejects_an_overlong_query(client):
    response = client.get("/api/search", params={"q": "x" * 201})

    assert response.status_code == 422
    assert "error" in response.json()


def test_search_rejects_a_bad_limit(client):
    for limit in (0, 11, "many"):
        response = client.get("/api/search", params={"q": "Dhaka", "limit": limit})
        assert response.status_code == 422
        assert "limit" in response.json()["error"]


def test_upstream_server_error_becomes_502(client, fake_nominatim):
    fake_nominatim(lambda request: httpx.Response(500, text="boom"))

    response = client.get("/api/search", params={"q": "Dhaka"})

    assert response.status_code == 502
    assert "unavailable" in response.json()["error"]


def test_upstream_rate_limit_becomes_503(client, fake_nominatim):
    fake_nominatim(lambda request: httpx.Response(429))

    response = client.get("/api/search", params={"q": "Dhaka"})

    assert response.status_code == 503
    assert "busy" in response.json()["error"]


def test_upstream_timeout_becomes_502(client, fake_nominatim):
    def time_out(request):
        raise httpx.ReadTimeout("too slow", request=request)

    fake_nominatim(time_out)

    response = client.get("/api/search", params={"q": "Dhaka"})

    assert response.status_code == 502
    assert "unavailable" in response.json()["error"]


def test_upstream_garbage_becomes_502(client, fake_nominatim):
    fake_nominatim(lambda request: httpx.Response(200, text="<html>not json</html>"))

    response = client.get("/api/search", params={"q": "Dhaka"})

    assert response.status_code == 502


def test_upstream_unexpected_json_shape_becomes_502(client, fake_nominatim):
    fake_nominatim(respond_with({"error": "something else"}))

    response = client.get("/api/search", params={"q": "Dhaka"})

    assert response.status_code == 502


def test_repeated_search_is_served_from_cache(client, fake_nominatim):
    requests = fake_nominatim(respond_with([DHAKA]))

    first = client.get("/api/search", params={"q": "Dhaka"})
    second = client.get("/api/search", params={"q": "dhaka"})

    assert first.json()["results"] == second.json()["results"]
    assert len(requests) == 1


def test_failed_search_is_not_cached(client, fake_nominatim):
    responses = [httpx.Response(500), httpx.Response(200, json=[DHAKA])]
    requests = fake_nominatim(lambda request: responses.pop(0))

    first = client.get("/api/search", params={"q": "Dhaka"})
    second = client.get("/api/search", params={"q": "Dhaka"})

    assert first.status_code == 502
    assert second.status_code == 200
    assert len(requests) == 2
