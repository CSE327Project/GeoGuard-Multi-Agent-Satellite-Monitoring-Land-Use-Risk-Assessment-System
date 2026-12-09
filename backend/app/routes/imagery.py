from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.services import imagery

router = APIRouter(prefix="/api", tags=["imagery"])


@router.get(
    "/imagery",
    responses={200: {"content": {"image/png": {}}, "description": "Satellite image (PNG)"}},
)
async def satellite_image(
    south: float = Query(..., description="Southern edge of the area (latitude)"),
    west: float = Query(..., description="Western edge of the area (longitude)"),
    north: float = Query(..., description="Northern edge of the area (latitude)"),
    east: float = Query(..., description="Eastern edge of the area (longitude)"),
    zoom: int = Query(..., description="Map zoom level (0-19) the area is shown at"),
):
    """Satellite image of a map area, ready to download as a PNG."""
    png = await imagery.build_satellite_png(south, west, north, east, zoom)

    centre_lat = (south + north) / 2
    centre_lon = (west + east) / 2
    filename = f"GeoGuard_satellite_{centre_lat:.4f}_{centre_lon:.4f}_z{zoom}.png"
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
