"""Satellite image of the visible map area (FR4 / FR5).

The frontend sends the bounds and zoom level of the map the user is looking at.
We download the covering Esri World Imagery tiles, stitch them together, crop to
the exact area, add the required attribution and return one PNG.
"""

import asyncio
import io
import math

import httpx
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

from app.config import (
    GEOCODER_USER_AGENT,
    IMAGERY_TILE_URL,
    IMAGERY_TIMEOUT_SECONDS,
)
from app.errors import ApiError

TILE_SIZE = 256
PIXEL_TOLERANCE = 1e-6
MAX_ZOOM = 19
# Web-Mercator maps stop at about +/-85.05 degrees latitude.
MAX_LATITUDE = 85.0511
# Keeps one request small: 64 tiles is at most 2048 x 2048 pixels of imagery.
MAX_TILES = 64
MAX_PARALLEL_DOWNLOADS = 8
TILE_CACHE_MAX_ENTRIES = 256

ATTRIBUTION_FULL = "Imagery: Esri, Maxar, Earthstar Geographics, and the GIS User Community"
ATTRIBUTION_SHORT = "Imagery: Esri"

# Tests replace this with an httpx.MockTransport so no real network is used.
_transport: httpx.AsyncBaseTransport | None = None

# (zoom, x, y) -> tile image bytes. Oldest entry is dropped when full.
_tile_cache: dict[tuple[int, int, int], bytes] = {}


def clear_cache() -> None:
    _tile_cache.clear()


# ---------------------------------------------------------------- map maths


def to_pixel(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    """Latitude/longitude -> pixel position on the whole-world map at `zoom`."""
    world = TILE_SIZE * (2**zoom)
    x = (lon + 180.0) / 360.0 * world
    sin_lat = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + sin_lat) / (1 - sin_lat)) / (4 * math.pi)) * world
    return x, y


def plan_area(
    south: float, west: float, north: float, east: float, zoom: int
) -> tuple[tuple[float, float, float, float], range, range]:
    """Return the pixel box of the area plus the tile columns and rows covering it."""
    left, top = to_pixel(north, west, zoom)
    right, bottom = to_pixel(south, east, zoom)

    max_index = 2**zoom - 1

    def tile_span(start: float, end: float) -> range:
        # A tiny tolerance (far below one pixel) stops an edge that sits exactly
        # on a tile border, give or take floating-point noise, from pulling in a
        # whole extra tile.
        first = max(0, int((start + PIXEL_TOLERANCE) // TILE_SIZE))
        last = min(max_index, int((end - PIXEL_TOLERANCE) // TILE_SIZE))
        return range(first, max(first, last) + 1)

    columns = tile_span(left, right)
    rows = tile_span(top, bottom)
    return (left, top, right, bottom), columns, rows


def validate_area(
    south: float, west: float, north: float, east: float, zoom: int
) -> None:
    if not (-MAX_LATITUDE <= south < north <= MAX_LATITUDE):
        raise ApiError(
            "Invalid map area: 'south' must be below 'north', and both must "
            f"be between -{MAX_LATITUDE:g} and {MAX_LATITUDE:g}.",
            422,
        )
    if not (-180 <= west < east <= 180):
        raise ApiError(
            "Invalid map area: 'west' must be left of 'east', and both must be "
            "between -180 and 180. Pan the map back so it does not cross the "
            "edge of the world and try again.",
            422,
        )
    if not (0 <= zoom <= MAX_ZOOM):
        raise ApiError(f"Invalid zoom: it must be between 0 and {MAX_ZOOM}.", 422)


# ---------------------------------------------------------------- downloading


def _cache_put(key: tuple[int, int, int], data: bytes) -> None:
    if len(_tile_cache) >= TILE_CACHE_MAX_ENTRIES:
        _tile_cache.pop(next(iter(_tile_cache)))
    _tile_cache[key] = data


async def _download_tile(
    client: httpx.AsyncClient, zoom: int, x: int, y: int
) -> bytes:
    key = (zoom, x, y)
    cached = _tile_cache.get(key)
    if cached is not None:
        return cached

    url = IMAGERY_TILE_URL.format(z=zoom, x=x, y=y)
    last_problem = "no response"
    for _attempt in range(2):  # one retry for a flaky connection
        try:
            response = await client.get(url)
        except httpx.HTTPError as error:
            last_problem = type(error).__name__
            continue

        if response.status_code == 404:
            raise ApiError(
                "Satellite imagery is not available for this area at this zoom "
                "level. Zoom out and try again.",
                404,
            )
        if response.status_code == 200:
            _cache_put(key, response.content)
            return response.content
        last_problem = f"HTTP {response.status_code}"

    raise ApiError(
        "Satellite imagery is unavailable right now. Please try again "
        f"({last_problem}).",
        502,
    )


# ---------------------------------------------------------------- image building


def _decode_tile(data: bytes) -> Image.Image:
    try:
        tile = Image.open(io.BytesIO(data))
        tile.load()
    except (UnidentifiedImageError, OSError):
        raise ApiError("Satellite imagery provider returned an unreadable tile.", 502)
    if tile.size != (TILE_SIZE, TILE_SIZE):
        raise ApiError("Satellite imagery provider returned an unexpected tile size.", 502)
    return tile.convert("RGB")


def _add_attribution(image: Image.Image) -> None:
    """Draw the imagery credit on a dark strip along the bottom edge."""
    draw = ImageDraw.Draw(image, "RGBA")
    font = ImageFont.load_default(size=12)
    for text in (ATTRIBUTION_FULL, ATTRIBUTION_SHORT):
        text_width = draw.textlength(text, font=font)
        if text_width + 12 <= image.width:
            strip_height = 20
            if image.height < strip_height * 2:
                return  # too small to cover without hiding the picture
            top = image.height - strip_height
            draw.rectangle([0, top, image.width, image.height], fill=(0, 0, 0, 150))
            draw.text((6, top + 3), text, font=font, fill=(255, 255, 255, 255))
            return


async def build_satellite_png(
    south: float, west: float, north: float, east: float, zoom: int
) -> bytes:
    validate_area(south, west, north, east, zoom)
    (left, top, right, bottom), columns, rows = plan_area(
        south, west, north, east, zoom
    )

    if len(columns) * len(rows) > MAX_TILES:
        raise ApiError(
            "The selected area is too large to download at this zoom level. "
            "Zoom out less, or zoom in on a smaller area, and try again.",
            422,
        )

    gate = asyncio.Semaphore(MAX_PARALLEL_DOWNLOADS)

    async def limited(client: httpx.AsyncClient, x: int, y: int) -> bytes:
        async with gate:
            return await _download_tile(client, zoom, x, y)

    async with httpx.AsyncClient(
        timeout=IMAGERY_TIMEOUT_SECONDS,
        headers={"User-Agent": GEOCODER_USER_AGENT},
        transport=_transport,
    ) as client:
        coordinates = [(x, y) for y in rows for x in columns]
        tiles = await asyncio.gather(*(limited(client, x, y) for x, y in coordinates))

    canvas = Image.new("RGB", (len(columns) * TILE_SIZE, len(rows) * TILE_SIZE))
    for (x, y), data in zip(coordinates, tiles):
        canvas.paste(
            _decode_tile(data),
            ((x - columns.start) * TILE_SIZE, (y - rows.start) * TILE_SIZE),
        )

    origin_x = columns.start * TILE_SIZE
    origin_y = rows.start * TILE_SIZE
    crop_box = (
        round(left - origin_x),
        round(top - origin_y),
        max(round(right - origin_x), round(left - origin_x) + 1),
        max(round(bottom - origin_y), round(top - origin_y) + 1),
    )
    result = canvas.crop(crop_box)
    _add_attribution(result)

    output = io.BytesIO()
    result.save(output, format="PNG")
    return output.getvalue()
