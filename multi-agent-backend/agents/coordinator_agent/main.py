
from datetime import date
from pathlib import Path
from typing import Optional

import httpx

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    Form,
    HTTPException
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from starlette.concurrency import run_in_threadpool

from agents.coordinator_agent.graph import process_user_request


# ============================================================
# CONFIGURATION
# ============================================================

LAND_USE_AGENT_URL = "http://127.0.0.1:8000"
SATELLITE_AGENT_URL = "http://127.0.0.1:8002"
CHANGE_DETECTION_AGENT_URL = "http://127.0.0.1:8003"

MAX_LAND_USE_FILE_SIZE = 10 * 1024 * 1024
MAX_CHANGE_FILE_SIZE = 150 * 1024 * 1024

ALLOWED_LAND_USE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/tiff"
}

ALLOWED_RASTER_EXTENSIONS = {
    ".tif",
    ".tiff"
}

HTTP_TIMEOUT = httpx.Timeout(
    timeout=180,
    connect=20
)


# ============================================================
# FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="GeoGuard Coordinator Agent",
    description=(
        "Central coordinator for GeoGuard satellite search, "
        "land-use classification, and change detection."
    ),
    version="4.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ============================================================
# SATELLITE SEARCH REQUEST VALIDATION
# ============================================================

class SatelliteSearchRequest(BaseModel):

    bbox: list[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description=(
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
                "Invalid bounding box. Check longitude and latitude."
            )

        if self.start_date > self.end_date:
            raise ValueError(
                "Start date must be before or equal to end date."
            )

        return self


# ============================================================
# COMMON HELPERS
# ============================================================

def agent_error_detail(response: httpx.Response):

    try:
        data = response.json()

        if isinstance(data, dict):
            return data.get("detail", data)

        return data

    except Exception:
        return response.text[:1500]


def raise_agent_error(
    response: httpx.Response,
    agent_name: str
):

    detail = agent_error_detail(response)

    status_code = (
        502 if response.status_code >= 500
        else response.status_code
    )

    raise HTTPException(
        status_code=status_code,
        detail={
            "agent": agent_name,
            "message": (
                "The specialist agent could not complete "
                "the request."
            ),
            "agent_detail": detail
        }
    )


async def read_upload(
    upload: UploadFile,
    max_size: int,
    label: str
):

    content = await upload.read(max_size + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail=f"{label} is empty."
        )

    if len(content) > max_size:
        raise HTTPException(
            status_code=413,
            detail=f"{label} exceeds the allowed file size."
        )

    return content


def validate_raster_filename(
    filename: str,
    label: str
):

    if Path(filename).suffix.lower() not in ALLOWED_RASTER_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"{label} must be a .tif or .tiff GeoTIFF file."
        )


# ============================================================
# SATELLITE DATA AGENT COMMUNICATION
# ============================================================

async def call_satellite_agent(
    request: SatelliteSearchRequest
):

    payload = {
        "bbox": request.bbox,
        "start_date": request.start_date.isoformat(),
        "end_date": request.end_date.isoformat(),
        "max_cloud_cover": request.max_cloud_cover,
        "limit": request.limit
    }

    try:

        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT
        ) as client:

            response = await client.post(
                f"{SATELLITE_AGENT_URL}/agents/satellite/search",
                json=payload
            )

        if not response.is_success:
            raise_agent_error(
                response,
                "Satellite Data Agent"
            )

        return response.json()

    except HTTPException:
        raise

    except httpx.RequestError as exc:

        raise HTTPException(
            status_code=503,
            detail=(
                "Satellite Data Agent is unavailable. "
                f"Connection error: {str(exc)}"
            )
        )

    except ValueError:

        raise HTTPException(
            status_code=502,
            detail=(
                "Satellite Data Agent returned "
                "an invalid response."
            )
        )


# ============================================================
# LAND-USE AGENT COMMUNICATION
# ============================================================

async def call_land_use_agent(
    filename: str,
    content_type: str,
    content: bytes
):

    files = {
        "file": (
            filename,
            content,
            content_type
        )
    }

    try:

        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT
        ) as client:

            response = await client.post(
                f"{LAND_USE_AGENT_URL}/agents/land-use/predict",
                files=files
            )

        if not response.is_success:
            raise_agent_error(
                response,
                "Land-use Classification Agent"
            )

        return response.json()

    except HTTPException:
        raise

    except httpx.RequestError as exc:

        raise HTTPException(
            status_code=503,
            detail=(
                "Land-use Classification Agent is unavailable. "
                f"Connection error: {str(exc)}"
            )
        )

    except ValueError:

        raise HTTPException(
            status_code=502,
            detail="Land-use Agent returned an invalid response."
        )


# ============================================================
# CHANGE DETECTION AGENT COMMUNICATION
# ============================================================

async def call_change_detection_agent(
    filename1: str,
    content1: bytes,
    filename2: str,
    content2: bytes,
    threshold: float
):

    files = {
        "date1": (
            filename1,
            content1,
            "image/tiff"
        ),
        "date2": (
            filename2,
            content2,
            "image/tiff"
        )
    }

    try:

        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT
        ) as client:

            response = await client.post(
                (
                    f"{CHANGE_DETECTION_AGENT_URL}"
                    "/agents/change-detection/predict"
                ),
                params={
                    "threshold": threshold
                },
                files=files
            )

        if not response.is_success:
            raise_agent_error(
                response,
                "Change Detection Agent"
            )

        forwarded_headers = {
            "Content-Disposition": (
                'attachment; filename="geoguard_change_mask.png"'
            ),
            "X-Intent": "change_detection",
            "X-Status": "completed"
        }

        for header in [
            "X-Changed-Pixels",
            "X-Total-Pixels",
            "X-Changed-Percentage",
            "X-Image-Height",
            "X-Image-Width",
            "X-Threshold",
            "X-Model"
        ]:

            if header in response.headers:
                forwarded_headers[header] = response.headers[header]

        return Response(
            content=response.content,
            media_type="image/png",
            headers=forwarded_headers
        )

    except HTTPException:
        raise

    except httpx.RequestError as exc:

        raise HTTPException(
            status_code=503,
            detail=(
                "Change Detection Agent is unavailable. "
                f"Connection error: {str(exc)}"
            )
        )


# ============================================================
# HOME
# ============================================================

@app.get("/")
async def home():

    return {
        "project": "GeoGuard",
        "agent": "Coordinator Agent",
        "status": "running",
        "version": "4.1.0",
        "connected_agents": [
            "Satellite Data Agent",
            "Land-use Classification Agent",
            "Change Detection Agent"
        ],
        "documentation": "/docs"
    }


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get("/health")
async def health():

    agents = {
        "land_use_agent": f"{LAND_USE_AGENT_URL}/health",
        "satellite_data_agent": f"{SATELLITE_AGENT_URL}/health",
        "change_detection_agent": f"{CHANGE_DETECTION_AGENT_URL}/health"
    }

    results = {}

    async with httpx.AsyncClient(timeout=10) as client:

        for name, url in agents.items():

            try:

                response = await client.get(url)

                if response.is_success:

                    results[name] = response.json()

                else:

                    results[name] = {
                        "status": "unavailable",
                        "http_status": response.status_code
                    }

            except httpx.RequestError as exc:

                results[name] = {
                    "status": "unavailable",
                    "error": str(exc)
                }

    all_healthy = all(
        item.get("status") == "healthy"
        for item in results.values()
    )

    return {
        "coordinator_status": "healthy",
        "specialist_agents": results,
        "all_agents_connected": all_healthy
    }


# ============================================================
# LIST CONNECTED AGENTS
# ============================================================

@app.get("/coordinator/agents")
async def list_agents():

    return {
        "coordinator": {
            "name": "GeoGuard Coordinator Agent",
            "port": 8001,
            "role": "Request understanding and task delegation"
        },

        "agents": [
            {
                "name": "Land-use Classification Agent",
                "port": 8000,
                "url": LAND_USE_AGENT_URL
            },
            {
                "name": "Satellite Data Agent",
                "port": 8002,
                "url": SATELLITE_AGENT_URL
            },
            {
                "name": "Change Detection Agent",
                "port": 8003,
                "url": CHANGE_DETECTION_AGENT_URL
            }
        ]
    }


# ============================================================
# DIRECT SATELLITE SEARCH
# ============================================================

@app.post("/coordinator/search-satellite")
async def coordinator_search_satellite(
    request: SatelliteSearchRequest
):

    return await call_satellite_agent(request)


# ============================================================
# DIRECT LAND-USE CLASSIFICATION
# ============================================================

@app.post("/coordinator/analyze-land-use")
async def coordinator_analyze_land_use(
    file: UploadFile = File(...)
):

    if file.content_type not in ALLOWED_LAND_USE_TYPES:

        raise HTTPException(
            status_code=400,
            detail="Upload a JPG, PNG, WEBP, or TIFF image."
        )

    content = await read_upload(
        file,
        MAX_LAND_USE_FILE_SIZE,
        "Image"
    )

    return await call_land_use_agent(
        file.filename or "satellite_image",
        file.content_type or "application/octet-stream",
        content
    )


# ============================================================
# DIRECT CHANGE DETECTION
# ============================================================

@app.post("/coordinator/analyze-change")
async def coordinator_analyze_change(
    date1: UploadFile = File(...),
    date2: UploadFile = File(...),
    threshold: float = Form(0.5)
):

    if not 0 < threshold < 1:

        raise HTTPException(
            status_code=400,
            detail=(
                "Threshold must be greater than 0 "
                "and less than 1."
            )
        )

    filename1 = date1.filename or "date1.tif"
    filename2 = date2.filename or "date2.tif"

    validate_raster_filename(filename1, "Date 1")
    validate_raster_filename(filename2, "Date 2")

    content1 = await read_upload(
        date1,
        MAX_CHANGE_FILE_SIZE,
        "Date 1 image"
    )

    content2 = await read_upload(
        date2,
        MAX_CHANGE_FILE_SIZE,
        "Date 2 image"
    )

    return await call_change_detection_agent(
        filename1,
        content1,
        filename2,
        content2,
        threshold
    )


# ============================================================
# INTELLIGENT REQUEST RESPONSE HELPER
# ============================================================

def awaiting_input(
    intent: str,
    message: str,
    required_inputs: list[str],
    decision: dict
):

    return {
        "agent": "GeoGuard Coordinator Agent",
        "intent": intent,
        "status": "awaiting_input",
        "message": message,
        "required_inputs": required_inputs,
        "decision": decision
    }


# ============================================================
# GEMINI + LANGGRAPH INTELLIGENT REQUEST
# ============================================================

@app.post("/coordinator/understand-request")
async def understand_request(
    message: str = Form(...),
    file: Optional[UploadFile] = File(None),
    date1: Optional[UploadFile] = File(None),
    date2: Optional[UploadFile] = File(None),
    threshold: float = Form(0.5)
):

    if not message or not message.strip():

        raise HTTPException(
            status_code=400,
            detail="Please enter a request."
        )

    if not 0 < threshold < 1:

        raise HTTPException(
            status_code=400,
            detail=(
                "Threshold must be greater than 0 "
                "and less than 1."
            )
        )

    # --------------------------------------------------------
    # CLASSIFY THE USER REQUEST
    # --------------------------------------------------------

    try:

        workflow = await run_in_threadpool(
            process_user_request,
            message.strip()
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except Exception as exc:

        raise HTTPException(
            status_code=503,
            detail=(
                "The AI Coordinator could not classify "
                "this request. Check the Gemini API "
                "configuration and connection. "
                f"Details: {str(exc)}"
            )
        )

    decision = workflow["decision"]
    routing = workflow["routing"]

    intent = decision.get("intent", "unclear")

    # --------------------------------------------------------
    # SATELLITE SEARCH
    # --------------------------------------------------------

    if intent == "satellite_search":

        bbox = decision.get("bbox")
        start_date = decision.get("start_date")
        end_date = decision.get("end_date")

        missing = []

        if not bbox:
            missing.append(
                "A bounding box with four coordinates"
            )

        if not start_date:
            missing.append("A start date")

        if not end_date:
            missing.append("An end date")

        if missing:

            return awaiting_input(
                "satellite_search",
                (
                    "I understood that you want to search "
                    "for Sentinel-2 satellite imagery. "
                    "Please provide the missing search information."
                ),
                missing,
                decision
            )

        try:

            search_request = SatelliteSearchRequest(
                bbox=bbox,
                start_date=start_date,
                end_date=end_date,
                max_cloud_cover=decision.get(
                    "max_cloud_cover",
                    20
                ),
                limit=decision.get(
                    "limit",
                    10
                )
            )

        except Exception as exc:

            return awaiting_input(
                "satellite_search",
                (
                    "The satellite search details need correction: "
                    f"{str(exc)}"
                ),
                ["Valid bounding box and date range"],
                decision
            )

        result = await call_satellite_agent(search_request)

        return {
            "agent": "GeoGuard Coordinator Agent",
            "intent": "satellite_search",
            "status": "completed",
            "selected_agent": routing["selected_agent"],
            "message": "Satellite catalogue search completed.",
            "result": result,
            "decision": decision
        }

    # --------------------------------------------------------
    # LAND-USE CLASSIFICATION
    # --------------------------------------------------------

    if intent == "land_use":

        if file is None:

            return awaiting_input(
                "land_use",
                (
                    "I understood that you want to classify "
                    "a satellite image. Please upload one "
                    "JPG, PNG, WEBP, or TIFF image."
                ),
                ["One satellite or aerial image"],
                decision
            )

        if file.content_type not in ALLOWED_LAND_USE_TYPES:

            raise HTTPException(
                status_code=400,
                detail="Upload a JPG, PNG, WEBP, or TIFF image."
            )

        content = await read_upload(
            file,
            MAX_LAND_USE_FILE_SIZE,
            "Image"
        )

        result = await call_land_use_agent(
            file.filename or "satellite_image",
            file.content_type or "application/octet-stream",
            content
        )

        return {
            "agent": "GeoGuard Coordinator Agent",
            "intent": "land_use",
            "status": "completed",
            "selected_agent": routing["selected_agent"],
            "message": "Land-use classification completed.",
            "result": result,
            "decision": decision
        }

    # --------------------------------------------------------
    # CHANGE DETECTION
    # --------------------------------------------------------

    if intent == "change_detection":

        if date1 is None or date2 is None:

            missing = []

            if date1 is None:
                missing.append("First-date GeoTIFF image")

            if date2 is None:
                missing.append("Second-date GeoTIFF image")

            return awaiting_input(
                "change_detection",
                (
                    "I understood that you want to detect "
                    "changes between two satellite images. "
                    "Please upload both GeoTIFF images of "
                    "the same area from different dates."
                ),
                missing,
                decision
            )

        filename1 = date1.filename or "date1.tif"
        filename2 = date2.filename or "date2.tif"

        validate_raster_filename(filename1, "Date 1")
        validate_raster_filename(filename2, "Date 2")

        content1 = await read_upload(
            date1,
            MAX_CHANGE_FILE_SIZE,
            "Date 1 image"
        )

        content2 = await read_upload(
            date2,
            MAX_CHANGE_FILE_SIZE,
            "Date 2 image"
        )

        result = await call_change_detection_agent(
            filename1,
            content1,
            filename2,
            content2,
            threshold
        )

        return result

    # --------------------------------------------------------
    # UNCLEAR REQUEST
    # --------------------------------------------------------

    return {
        "agent": "GeoGuard Coordinator Agent",
        "intent": "unclear",
        "status": "clarification_required",
        "selected_agent": routing.get(
            "selected_agent",
            "Coordinator Agent"
        ),
        "message": (
            decision.get("clarification")
            or (
                "Please explain whether you want satellite "
                "search, land-use classification, or "
                "change detection."
            )
        ),
        "decision": decision
    }


# ============================================================
# LAND-USE WORKFLOW INFORMATION
# ============================================================

@app.get("/coordinator/land-use-plan")
async def create_land_use_plan():

    return {
        "workflow": "Land-use Classification",

        "steps": [
            "Receive one satellite or aerial image.",
            "Validate the uploaded image.",
            "Send the image to the Land-use Classification Agent.",
            "Preprocess the image using the trained model transform.",
            "Run EuroSAT ResNet18 inference.",
            "Return the predicted class and top three predictions."
        ],

        "model": "EuroSAT ResNet18",

        "output": (
            "Land-use class and confidence scores"
        )
    }


# ============================================================
# CHANGE-DETECTION WORKFLOW INFORMATION
# ============================================================

@app.get("/coordinator/change-detection-plan")
async def create_change_detection_plan():

    return {
        "workflow": "Satellite Change Detection",

        "steps": [
            "Receive two satellite GeoTIFF images.",
            "Validate file formats and file sizes.",
            "Send both images to the Change Detection Agent.",
            "Preprocess the images into compatible patches.",
            "Run Siamese U-Net inference.",
            "Generate a change mask.",
            "Return the change map and change statistics."
        ],

        "model": "Siamese U-Net",

        "input": (
            "Two compatible 13-band GeoTIFF images "
            "from the same geographical area."
        ),

        "output": (
            "PNG change map and change statistics."
        )
    }
