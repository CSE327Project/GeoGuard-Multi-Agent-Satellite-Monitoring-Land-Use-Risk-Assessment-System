from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.services import imagery

router = APIRouter(prefix="/api", tags=["imagery"])


@router.get(
    "/imagery",
    responses={200: {"content": {"image/png": {}}, "description": "Map image (PNG)"}},
)
async def map_image(
    south: float = Query(..., description="Southern edge of the area (latitude)"),
    west: float = Query(..., description="Western edge of the area (longitude)"),
    north: float = Query(..., description="Northern edge of the area (latitude)"),
    east: float = Query(..., description="Eastern edge of the area (longitude)"),
    zoom: int = Query(..., description="Map zoom level the area is shown at"),
    layer: Literal["satellite", "street", "terrain"] = Query(
        "satellite", description="Which base map to download"
    ),
):
    """Image of a map area in the chosen base layer, ready to download as a PNG."""
    png = await imagery.build_map_png(layer, south, west, north, east, zoom)

    centre_lat = (south + north) / 2
    centre_lon = (west + east) / 2
    filename = f"GeoGuard_{layer}_{centre_lat:.4f}_{centre_lon:.4f}_z{zoom}.png"
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
