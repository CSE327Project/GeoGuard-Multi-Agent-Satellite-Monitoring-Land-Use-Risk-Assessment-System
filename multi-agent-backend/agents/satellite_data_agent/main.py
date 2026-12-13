
from datetime import date
from typing import List

import httpx

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from pydantic import (
    BaseModel,
    Field,
    model_validator
)


# ============================================================
# 1. CONFIGURATION
# ============================================================

STAC_SEARCH_URL = (
    "https://stac.dataspace.copernicus.eu/v1/search"
)

COLLECTION = "sentinel-2-l2a"

HTTP_TIMEOUT = httpx.Timeout(
    timeout=90,
    connect=20
)


# ============================================================
# 2. FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="GeoGuard Satellite Data Agent",
    description=(
        "Searches the Copernicus Sentinel-2 "
        "Level-2A satellite catalogue."
    ),
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ============================================================
# 3. REQUEST VALIDATION
# ============================================================

class SatelliteSearchRequest(BaseModel):

    bbox: List[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description=(
            "Bounding box: "
            "[minimum longitude, minimum latitude, "
            "maximum longitude, maximum latitude]"
        )
    )

    start_date: date
    end_date: date

    max_cloud_cover: float = Field(
        default=20,
        ge=0,
        le=100
    )

    limit: int = Field(
        default=10,
        ge=1,
        le=100
    )

    @model_validator(mode="after")
    def validate_search(self):

        min_lon, min_lat, max_lon, max_lat = self.bbox

        if not (
            -180 <= min_lon < max_lon <= 180
            and -90 <= min_lat < max_lat <= 90
        ):
            raise ValueError(
                "Invalid bounding box coordinates."
            )

        if self.start_date > self.end_date:
            raise ValueError(
                "Start date must be before or equal to end date."
            )

        return self


# ============================================================
# 4. HOME
# ============================================================

@app.get("/")
def home():

    return {
        "project": "GeoGuard",
        "agent": "Satellite Data Agent",
        "status": "running",
        "version": "2.0.0",
        "satellite_source": "Copernicus Sentinel-2",
        "catalogue": "STAC API",
        "collection": COLLECTION
    }


# ============================================================
# 5. HEALTH CHECK
# ============================================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "agent": "Satellite Data Agent",
        "catalogue": "Copernicus STAC",
        "collection": COLLECTION
    }


# ============================================================
# 6. AGENT INFORMATION
# ============================================================

@app.get("/agent/info")
def agent_info():

    return {
        "agent_name": "Satellite Data Agent",
        "satellite_mission": "Sentinel-2",
        "collection": COLLECTION,
        "data_level": "Level-2A",
        "capabilities": [
            "Search imagery by geographical coordinates",
            "Filter by acquisition date",
            "Filter by cloud coverage",
            "Return product metadata",
            "Return available asset information",
            "Return product geographical footprints"
        ],
        "limitations": [
            "Search returns catalogue metadata.",
            "Satellite image files are not downloaded.",
            "Image analysis requires a separate processing workflow."
        ]
    }


# ============================================================
# 7. FORMAT SATELLITE ASSETS
# ============================================================

def format_assets(feature):

    formatted_assets = {}

    for name, asset in feature.get("assets", {}).items():

        if not isinstance(asset, dict):
            continue

        formatted_assets[name] = {
            "title": asset.get("title"),
            "type": asset.get("type"),
            "roles": asset.get("roles", []),
            "href": asset.get("href")
        }

    return formatted_assets


# ============================================================
# 8. FORMAT SATELLITE PRODUCTS
# ============================================================

def format_feature(feature):

    properties = feature.get("properties", {})

    return {
        "product_id": feature.get("id"),

        "collection": feature.get("collection"),

        "acquisition_date": properties.get("datetime"),

        "cloud_cover_percent": properties.get(
            "eo:cloud_cover"
        ),

        "satellite": properties.get("platform"),

        "instruments": properties.get("instruments", []),

        "processing_level": properties.get(
            "processing:level"
        ),

        "geometry": feature.get("geometry"),

        "bbox": feature.get("bbox"),

        "assets": format_assets(feature)
    }


# ============================================================
# 9. COPERNICUS SEARCH REQUEST
# ============================================================

async def search_copernicus(payload):

    try:

        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT,
            follow_redirects=True
        ) as client:

            response = await client.post(
                STAC_SEARCH_URL,
                json=payload,
                headers={
                    "Accept": "application/geo+json",
                    "Content-Type": "application/json"
                }
            )

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise HTTPException(
                    status_code=502,
                    detail="Invalid response from Copernicus STAC."
                )

            return data

    except httpx.HTTPStatusError as error:

        raise HTTPException(
            status_code=502,
            detail={
                "agent": "Satellite Data Agent",
                "message": "Copernicus catalogue returned an error.",
                "http_status": error.response.status_code,
                "details": error.response.text[:1000]
            }
        )

    except httpx.TimeoutException:

        raise HTTPException(
            status_code=504,
            detail="Copernicus satellite catalogue request timed out."
        )

    except httpx.RequestError as error:

        raise HTTPException(
            status_code=503,
            detail=(
                "Could not connect to Copernicus STAC: "
                f"{str(error)}"
            )
        )

    except ValueError:

        raise HTTPException(
            status_code=502,
            detail="Copernicus returned invalid JSON."
        )


# ============================================================
# 10. SEARCH SENTINEL-2 IMAGERY
# ============================================================

@app.post("/agents/satellite/search")
async def search_satellite(
    request: SatelliteSearchRequest
):

    start_datetime = (
        f"{request.start_date.isoformat()}T00:00:00Z"
    )

    end_datetime = (
        f"{request.end_date.isoformat()}T23:59:59Z"
    )

    payload = {
        "collections": [COLLECTION],

        "bbox": request.bbox,

        "datetime": (
            f"{start_datetime}/{end_datetime}"
        ),

        "query": {
            "eo:cloud_cover": {
                "lte": request.max_cloud_cover
            }
        },

        "limit": request.limit,

        "sortby": [
            {
                "field": "properties.datetime",
                "direction": "desc"
            }
        ]
    }

    catalogue_data = await search_copernicus(payload)

    features = catalogue_data.get("features", [])

    if not isinstance(features, list):
        raise HTTPException(
            status_code=502,
            detail="Invalid satellite feature list returned by Copernicus."
        )

    results = [
        format_feature(feature)
        for feature in features
        if isinstance(feature, dict)
    ]

    return {
        "agent": "Satellite Data Agent",

        "status": "completed",

        "satellite": "Sentinel-2",

        "collection": COLLECTION,

        "search_parameters": {
            "bbox": request.bbox,
            "start_date": str(request.start_date),
            "end_date": str(request.end_date),
            "maximum_cloud_cover": request.max_cloud_cover,
            "requested_limit": request.limit
        },

        "total_results": len(results),

        "satellite_images": results,

        "pagination": {
            "has_more_results": bool(
                catalogue_data.get("links", [])
            ),
            "next_link_available": any(
                link.get("rel") == "next"
                for link in catalogue_data.get("links", [])
                if isinstance(link, dict)
            )
        },

        "message": (
            "Satellite catalogue search completed."
            if results
            else "No matching satellite products were found."
        ),

        "note": (
            "These results contain satellite catalogue metadata "
            "and available asset references. Actual satellite "
            "image files have not been downloaded or processed."
        )
    }


# ============================================================
# 11. CATALOGUE CONNECTION INFORMATION
# ============================================================

@app.get("/agent/catalogue")
def catalogue_information():

    return {
        "provider": "Copernicus Data Space Ecosystem",
        "api_type": "STAC API",
        "search_endpoint": STAC_SEARCH_URL,
        "collection": COLLECTION,
        "satellite": "Sentinel-2",
        "processing_level": "Level-2A",
        "status": "configured"
    }
