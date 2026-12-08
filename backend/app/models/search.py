from pydantic import BaseModel


class Place(BaseModel):
    name: str
    lat: float
    lon: float
    kind: str | None = None
    # [south, north, west, east] in degrees, when the geocoder provides it.
    bounding_box: list[float] | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[Place]
