import io
import math

import httpx
import pytest
from PIL import Image

from app.services import imagery


# ------------------------------------------------------------------ helpers


def pixel_to_lonlat(px, py, zoom):
    """Inverse of imagery.to_pixel, written independently for the tests."""
    world = 256 * 2**zoom
    lon = px / world * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * py / world))))
    return lat, lon


def area(left, top, right, bottom, zoom):
    """Query parameters for the world-pixel box (left, top)-(right, bottom)."""
    north, west = pixel_to_lonlat(left, top, zoom)
    south, east = pixel_to_lonlat(right, bottom, zoom)
    return {"south": south, "west": west, "north": north, "east": east, "zoom": zoom}


def tile_color(x, y):
    return (100 + x * 20, 100 + y * 20, 200)


def tile_png(color=(120, 140, 160), size=(256, 256)):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def zyx(request):
    """(z, y, x) from an Esri-style .../tile/{z}/{y}/{x} URL."""
    z, y, x = request.url.path.split("/")[-3:]
    return int(z), int(y), int(x)


def colored_tiles(request):
    _, y, x = zyx(request)
    return httpx.Response(200, content=tile_png(tile_color(x, y)))


def open_png(response):
    return Image.open(io.BytesIO(response.content))


# ------------------------------------------------------------------ map maths


def test_to_pixel_known_points():
    assert imagery.to_pixel(0, 0, 0) == pytest.approx((128, 128))
    assert imagery.to_pixel(0, -180, 3) == pytest.approx((0, 1024))
    # The top edge of the Web-Mercator map is about 85.05 degrees north.
    assert imagery.to_pixel(85.0511, 0, 0)[1] == pytest.approx(0, abs=0.01)


# ------------------------------------------------------------------ success


def test_returns_a_stitched_cropped_png(client, fake_tile_server):
    fake_tile_server(colored_tiles)

    response = client.get("/api/imagery", params=area(300, 300, 700, 700, 2))

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="GeoGuard_satellite_'
    )
    image = open_png(response)
    assert image.size == (400, 400)
    # Each corner must come from the right tile (columns 1-2, rows 1-2).
    # Sample the bottom row above the attribution strip.
    assert image.getpixel((10, 10)) == tile_color(1, 1)
    assert image.getpixel((390, 10)) == tile_color(2, 1)
    assert image.getpixel((10, 370)) == tile_color(1, 2)
    assert image.getpixel((390, 370)) == tile_color(2, 2)


def test_downloads_only_the_tiles_it_needs_in_esri_order(client, fake_tile_server):
    requests = fake_tile_server(colored_tiles)

    client.get("/api/imagery", params=area(300, 300, 700, 700, 2))

    assert sorted(zyx(r) for r in requests) == [
        (2, 1, 1),
        (2, 1, 2),
        (2, 2, 1),
        (2, 2, 2),
    ]
    assert all(r.headers["user-agent"] for r in requests)


def test_an_area_exactly_on_a_tile_border_needs_just_one_tile(client, fake_tile_server):
    requests = fake_tile_server(colored_tiles)

    response = client.get("/api/imagery", params=area(256, 256, 512, 512, 2))

    assert response.status_code == 200
    assert len(requests) == 1
    assert open_png(response).size == (256, 256)


def test_whole_world_at_zoom_zero_is_a_single_tile(client, fake_tile_server):
    requests = fake_tile_server(colored_tiles)

    response = client.get(
        "/api/imagery",
        params={"south": -85.0511, "west": -180, "north": 85.0511, "east": 180, "zoom": 0},
    )

    assert response.status_code == 200
    assert len(requests) == 1
    assert open_png(response).size == (256, 256)


def test_image_carries_an_attribution_strip(client, fake_tile_server):
    fake_tile_server(colored_tiles)

    response = client.get("/api/imagery", params=area(300, 300, 700, 700, 2))

    image = open_png(response)
    # Far right of the bottom strip has no text, so it is the tile darkened.
    darkened = image.getpixel((395, 395))
    original = tile_color(2, 2)
    assert all(d < o for d, o in zip(darkened, original))
    # The same column just above the strip is untouched.
    assert image.getpixel((395, 370)) == original


def test_a_tiny_area_still_gives_an_image(client, fake_tile_server):
    fake_tile_server(colored_tiles)

    response = client.get("/api/imagery", params=area(300, 300, 360, 340, 2))

    assert response.status_code == 200
    assert open_png(response).size == (60, 40)


def test_jpeg_tiles_work_too(client, fake_tile_server):
    def jpeg_tiles(request):
        buffer = io.BytesIO()
        Image.new("RGB", (256, 256), (30, 90, 40)).save(buffer, format="JPEG")
        return httpx.Response(200, content=buffer.getvalue())

    fake_tile_server(jpeg_tiles)

    response = client.get("/api/imagery", params=area(300, 300, 700, 700, 2))

    assert response.status_code == 200
    assert open_png(response).size == (400, 400)


def test_a_repeat_download_reuses_cached_tiles(client, fake_tile_server):
    requests = fake_tile_server(colored_tiles)
    params = area(300, 300, 700, 700, 2)

    client.get("/api/imagery", params=params)
    first_count = len(requests)
    second = client.get("/api/imagery", params=params)

    assert second.status_code == 200
    assert len(requests) == first_count


# ------------------------------------------------------------------ bad input

GOOD = {"south": 23.7, "west": 90.3, "north": 23.9, "east": 90.5, "zoom": 12}


@pytest.mark.parametrize(
    "change",
    [
        {"south": 23.9},  # south == north
        {"south": 24.0},  # south above north
        {"north": 86},  # beyond the Web-Mercator limit
        {"south": -86},
        {"west": 90.5},  # west == east
        {"west": 91},  # west right of east
        {"west": -181},
        {"east": 181},
        {"zoom": -1},
        {"zoom": 20},
    ],
)
def test_rejects_an_invalid_area_or_zoom(client, fake_tile_server, change):
    requests = fake_tile_server(colored_tiles)

    response = client.get("/api/imagery", params={**GOOD, **change})

    assert response.status_code == 422
    assert "error" in response.json()
    assert requests == []


@pytest.mark.parametrize("missing", ["south", "west", "north", "east", "zoom"])
def test_every_parameter_is_required(client, missing):
    params = {k: v for k, v in GOOD.items() if k != missing}

    response = client.get("/api/imagery", params=params)

    assert response.status_code == 422
    assert missing in response.json()["error"]


def test_rejects_non_numeric_values(client):
    response = client.get("/api/imagery", params={**GOOD, "south": "abc"})

    assert response.status_code == 422
    assert "south" in response.json()["error"]


def test_rejects_an_area_that_needs_too_many_tiles(client, fake_tile_server):
    requests = fake_tile_server(colored_tiles)

    response = client.get(
        "/api/imagery",
        params={"south": -60, "west": -170, "north": 60, "east": 170, "zoom": 6},
    )

    assert response.status_code == 422
    assert "too large" in response.json()["error"]
    assert requests == []  # nothing was downloaded


# ------------------------------------------------------------------ provider problems

SINGLE_TILE = area(300, 300, 400, 400, 2)


def test_provider_error_is_retried_once_then_reported_as_502(client, fake_tile_server):
    requests = fake_tile_server(lambda request: httpx.Response(500))

    response = client.get("/api/imagery", params=SINGLE_TILE)

    assert response.status_code == 502
    assert "unavailable" in response.json()["error"]
    assert len(requests) == 2


def test_a_flaky_tile_succeeds_on_the_retry(client, fake_tile_server):
    responses = [httpx.Response(500), httpx.Response(200, content=tile_png())]
    requests = fake_tile_server(lambda request: responses.pop(0))

    response = client.get("/api/imagery", params=SINGLE_TILE)

    assert response.status_code == 200
    assert len(requests) == 2


def test_timeout_becomes_502(client, fake_tile_server):
    def time_out(request):
        raise httpx.ReadTimeout("too slow", request=request)

    fake_tile_server(time_out)

    response = client.get("/api/imagery", params=SINGLE_TILE)

    assert response.status_code == 502
    assert "unavailable" in response.json()["error"]


def test_missing_tile_tells_the_user_to_zoom_out(client, fake_tile_server):
    requests = fake_tile_server(lambda request: httpx.Response(404))

    response = client.get("/api/imagery", params=SINGLE_TILE)

    assert response.status_code == 404
    assert "Zoom out" in response.json()["error"]
    assert len(requests) == 1  # a missing tile is not retried


def test_unreadable_tile_becomes_502(client, fake_tile_server):
    fake_tile_server(lambda request: httpx.Response(200, content=b"<html>nope</html>"))

    response = client.get("/api/imagery", params=SINGLE_TILE)

    assert response.status_code == 502
    assert "unreadable" in response.json()["error"]


def test_wrong_sized_tile_becomes_502(client, fake_tile_server):
    fake_tile_server(
        lambda request: httpx.Response(200, content=tile_png(size=(100, 100)))
    )

    response = client.get("/api/imagery", params=SINGLE_TILE)

    assert response.status_code == 502
    assert "tile size" in response.json()["error"]


def test_failed_tiles_are_not_cached(client, fake_tile_server):
    responses = [httpx.Response(500), httpx.Response(500), httpx.Response(200, content=tile_png())]
    requests = fake_tile_server(lambda request: responses.pop(0))

    first = client.get("/api/imagery", params=SINGLE_TILE)
    second = client.get("/api/imagery", params=SINGLE_TILE)

    assert first.status_code == 502
    assert second.status_code == 200
    assert len(requests) == 3


# ------------------------------------------------------------------ map layers


def zxy(request):
    """(z, x, y) from an OpenStreetMap-style .../{z}/{x}/{y}.png URL."""
    z, x, y = request.url.path.split("/")[-3:]
    return int(z), int(x), int(y.removesuffix(".png"))


def street_style_tiles(request):
    _, x, y = zxy(request)
    return httpx.Response(200, content=tile_png(tile_color(x, y)))


@pytest.mark.parametrize("layer", ["street", "terrain"])
def test_street_and_terrain_download_the_matching_tiles(client, fake_tile_server, layer):
    requests = fake_tile_server(street_style_tiles)

    response = client.get(
        "/api/imagery", params={**area(300, 300, 700, 700, 2), "layer": layer}
    )

    assert response.status_code == 200
    # These providers use .../{z}/{x}/{y}.png, not Esri's .../{z}/{y}/{x}.
    assert sorted(zxy(r) for r in requests) == [(2, 1, 1), (2, 1, 2), (2, 2, 1), (2, 2, 2)]
    assert all(r.url.path.endswith(".png") for r in requests)
    assert all(r.headers["user-agent"] for r in requests)
    assert response.headers["content-disposition"].startswith(
        f'attachment; filename="GeoGuard_{layer}_'
    )
    image = open_png(response)
    assert image.size == (400, 400)
    # Tiles land in the right places (x = column, y = row).
    assert image.getpixel((10, 10)) == tile_color(1, 1)
    assert image.getpixel((390, 10)) == tile_color(2, 1)
    assert image.getpixel((10, 370)) == tile_color(1, 2)
    assert image.getpixel((390, 370)) == tile_color(2, 2)


def test_satellite_is_the_default_layer(client, fake_tile_server):
    requests = fake_tile_server(colored_tiles)

    response = client.get("/api/imagery", params=area(300, 300, 700, 700, 2))

    assert response.status_code == 200
    # Esri order: .../{z}/{y}/{x}
    assert sorted(zyx(r) for r in requests) == [(2, 1, 1), (2, 1, 2), (2, 2, 1), (2, 2, 2)]
    assert 'filename="GeoGuard_satellite_' in response.headers["content-disposition"]


@pytest.mark.parametrize("layer", ["satellite", "street", "terrain"])
def test_every_layer_carries_its_credit_line(client, fake_tile_server, layer):
    fake_tile_server(lambda request: httpx.Response(200, content=tile_png((120, 140, 160))))

    response = client.get(
        "/api/imagery", params={**area(300, 300, 700, 700, 2), "layer": layer}
    )

    image = open_png(response).convert("RGB")
    strip = [image.getpixel((x, y)) for x in range(image.width) for y in range(382, 398)]
    # The dark strip is there, and so is light text on it.
    assert any(all(c < 100 for c in pixel) for pixel in strip)
    assert any(all(c > 200 for c in pixel) for pixel in strip)
    assert image.getpixel((395, 370)) == (120, 140, 160)  # picture above is untouched


def test_layers_do_not_share_cached_tiles(client, fake_tile_server):
    requests = fake_tile_server(lambda request: httpx.Response(200, content=tile_png()))
    params = area(300, 300, 700, 700, 2)

    client.get("/api/imagery", params={**params, "layer": "satellite"})
    after_satellite = len(requests)
    client.get("/api/imagery", params={**params, "layer": "street"})
    after_street = len(requests)
    client.get("/api/imagery", params={**params, "layer": "street"})

    assert after_street == after_satellite * 2  # street fetched its own tiles
    assert len(requests) == after_street  # a repeat of street came from the cache


def test_terrain_stops_at_zoom_17(client, fake_tile_server):
    requests = fake_tile_server(street_style_tiles)

    ok = client.get("/api/imagery", params={**area(300, 300, 700, 700, 17), "layer": "terrain"})
    too_far = client.get("/api/imagery", params={**area(300, 300, 700, 700, 18), "layer": "terrain"})

    assert ok.status_code == 200
    assert too_far.status_code == 422
    message = too_far.json()["error"]
    assert "terrain" in message and "17" in message and "Zoom out" in message
    assert all(zxy(r)[0] == 17 for r in requests)  # nothing was fetched for zoom 18


def test_street_still_works_at_zoom_19(client, fake_tile_server):
    fake_tile_server(street_style_tiles)

    response = client.get("/api/imagery", params={**area(300, 300, 700, 700, 19), "layer": "street"})

    assert response.status_code == 200


def test_an_unknown_layer_is_refused(client, fake_tile_server):
    requests = fake_tile_server(colored_tiles)

    response = client.get("/api/imagery", params={**GOOD, "layer": "weather"})

    assert response.status_code == 422
    assert "layer" in response.json()["error"]
    assert requests == []
