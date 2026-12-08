"""Location search through OpenStreetMap Nominatim (FR4).

The browser calls our API instead of Nominatim directly, so the User-Agent,
caching and the one-request-per-second limit required by Nominatim's usage
policy are handled in one place.
"""

import asyncio
import time

import httpx

from app.config import (
    GEOCODER_TIMEOUT_SECONDS,
    GEOCODER_USER_AGENT,
    NOMINATIM_URL,
)
from app.errors import ApiError
from app.models.search import Place

CACHE_TTL_SECONDS = 3600
CACHE_MAX_ENTRIES = 256
# Nominatim allows at most one request per second.
MIN_SECONDS_BETWEEN_REQUESTS = 1.0

# Tests replace this with an httpx.MockTransport so no real network is used.
_transport: httpx.AsyncBaseTransport | None = None

_cache: dict[tuple[str, int], tuple[float, list[Place]]] = {}
_next_request_at = 0.0


def clear_cache() -> None:
    global _next_request_at
    _cache.clear()
    _next_request_at = 0.0


def _cache_get(key: tuple[str, int]) -> list[Place] | None:
    entry = _cache.get(key)
    if entry is None:
        return None
    stored_at, places = entry
    if time.monotonic() - stored_at > CACHE_TTL_SECONDS:
        del _cache[key]
        return None
    return places


def _cache_put(key: tuple[str, int], places: list[Place]) -> None:
    if len(_cache) >= CACHE_MAX_ENTRIES:
        oldest = min(_cache, key=lambda k: _cache[k][0])
        del _cache[oldest]
    _cache[key] = (time.monotonic(), places)


async def _wait_for_turn() -> None:
    """Space upstream calls at least MIN_SECONDS_BETWEEN_REQUESTS apart."""
    global _next_request_at
    now = time.monotonic()
    wait = max(0.0, _next_request_at - now)
    _next_request_at = max(now, _next_request_at) + MIN_SECONDS_BETWEEN_REQUESTS
    if wait > 0:
        await asyncio.sleep(wait)


def _parse_place(item: object) -> Place | None:
    """Turn one Nominatim result into a Place; return None if it is unusable."""
    if not isinstance(item, dict):
        return None
    try:
        lat = float(item["lat"])
        lon = float(item["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None

    name = item.get("display_name")
    if not isinstance(name, str) or not name.strip():
        return None

    bounding_box = None
    raw_box = item.get("boundingbox")
    if isinstance(raw_box, list) and len(raw_box) == 4:
        try:
            bounding_box = [float(value) for value in raw_box]
        except (TypeError, ValueError):
            bounding_box = None

    kind = item.get("type")
    return Place(
        name=name,
        lat=lat,
        lon=lon,
        kind=kind if isinstance(kind, str) else None,
        bounding_box=bounding_box,
    )


async def search_places(query: str, limit: int = 5) -> list[Place]:
    key = (query.lower(), limit)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    await _wait_for_turn()

    try:
        async with httpx.AsyncClient(
            timeout=GEOCODER_TIMEOUT_SECONDS,
            headers={"User-Agent": GEOCODER_USER_AGENT},
            transport=_transport,
        ) as client:
            response = await client.get(
                NOMINATIM_URL,
                params={"format": "jsonv2", "limit": limit, "q": query},
            )
    except httpx.HTTPError:
        raise ApiError(
            "Location search is unavailable right now. Please try again.", 502
        )

    if response.status_code == 429:
        raise ApiError(
            "Location search is busy. Please wait a moment and try again.", 503
        )
    if response.status_code != 200:
        raise ApiError(
            "Location search is unavailable right now. Please try again.", 502
        )

    try:
        raw_results = response.json()
    except ValueError:
        raise ApiError("Location search returned an unreadable response.", 502)
    if not isinstance(raw_results, list):
        raise ApiError("Location search returned an unreadable response.", 502)

    places = [p for p in (_parse_place(item) for item in raw_results) if p]
    _cache_put(key, places)
    return places
