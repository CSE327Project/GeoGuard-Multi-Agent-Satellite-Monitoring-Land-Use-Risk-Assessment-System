from fastapi import APIRouter, Query

from app.errors import ApiError
from app.models.search import SearchResponse
from app.services import geocoding

router = APIRouter(prefix="/api", tags=["search"])


@router.get("/search", response_model=SearchResponse)
async def search(
    q: str = Query(..., max_length=200, description="Place name or address"),
    limit: int = Query(5, ge=1, le=10),
):
    query = q.strip()
    if len(query) < 2:
        raise ApiError("Enter at least 2 characters to search for a place.", 422)

    results = await geocoding.search_places(query, limit)
    return SearchResponse(query=query, results=results)
