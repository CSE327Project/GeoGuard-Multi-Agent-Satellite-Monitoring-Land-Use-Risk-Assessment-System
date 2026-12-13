
import os
from datetime import date
from pathlib import Path
from typing import Literal, Optional, TypedDict

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field, ValidationError


# ============================================================
# ENVIRONMENT AND GEMINI CONFIGURATION
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


# ============================================================
# STRUCTURED ROUTING DECISION
# ============================================================

class RouteDecision(BaseModel):
    intent: Literal[
        "satellite_search",
        "land_use",
        "change_detection",
        "unclear"
    ] = Field(
        description="The single best task for the user's request."
    )

    confidence: float = Field(
        ge=0,
        le=1,
        description="Confidence score between 0 and 1."
    )

    explanation: str = Field(
        description="A short explanation of the routing decision."
    )

    required_inputs: list[str] = Field(
        default_factory=list,
        description="Information or files still needed to execute the task."
    )

    clarification: str = Field(
        default="",
        description="A helpful question if the request is unclear or incomplete."
    )

    bbox: Optional[list[float]] = Field(
        default=None,
        description=(
            "Bounding box in this order: "
            "[minimum longitude, minimum latitude, "
            "maximum longitude, maximum latitude]. "
            "Only extract explicitly supplied coordinates."
        )
    )

    start_date: Optional[str] = None
    end_date: Optional[str] = None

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


# ============================================================
# LANGGRAPH STATE
# ============================================================

class CoordinatorState(TypedDict, total=False):
    user_request: str
    decision: dict
    routing: dict


# ============================================================
# DECISION VALIDATION
# ============================================================

def validate_bbox(bbox):
    """
    Validate bounding box coordinates.

    Expected format:
    [minimum longitude, minimum latitude,
     maximum longitude, maximum latitude]
    """

    if bbox is None:
        return False

    if len(bbox) != 4:
        return False

    min_lon, min_lat, max_lon, max_lat = bbox

    if not all(
        isinstance(value, (int, float))
        for value in bbox
    ):
        return False

    if not (-180 <= min_lon <= 180):
        return False

    if not (-180 <= max_lon <= 180):
        return False

    if not (-90 <= min_lat <= 90):
        return False

    if not (-90 <= max_lat <= 90):
        return False

    if min_lon >= max_lon:
        return False

    if min_lat >= max_lat:
        return False

    return True


def validate_iso_date(value):
    """
    Check whether a date uses YYYY-MM-DD format.
    """

    if not value:
        return False

    try:
        date.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def normalize_decision(decision: RouteDecision):
    """
    Apply deterministic checks after Gemini classification.

    Gemini identifies the task. Python validates the extracted
    information before the Coordinator sends it to an agent.
    """

    data = decision.model_dump()

    required_inputs = list(data.get("required_inputs", []))

    intent = data["intent"]

    if intent == "satellite_search":

        if not validate_bbox(data.get("bbox")):
            data["bbox"] = None

            if "bounding_box" not in required_inputs:
                required_inputs.append("bounding_box")

        if not validate_iso_date(data.get("start_date")):
            data["start_date"] = None

            if "start_date" not in required_inputs:
                required_inputs.append("start_date")

        if not validate_iso_date(data.get("end_date")):
            data["end_date"] = None

            if "end_date" not in required_inputs:
                required_inputs.append("end_date")

        if (
            data.get("start_date")
            and data.get("end_date")
            and data["start_date"] > data["end_date"]
        ):
            data["start_date"] = None
            data["end_date"] = None

            required_inputs.extend([
                item for item in ["valid_start_date", "valid_end_date"]
                if item not in required_inputs
            ])

    elif intent == "land_use":

        # The actual uploaded file is checked by the FastAPI
        # Coordinator, not by the language model.
        pass

    elif intent == "change_detection":

        # The actual pair of uploaded GeoTIFF files is checked
        # by the FastAPI Coordinator and Change Detection Agent.
        pass

    data["required_inputs"] = required_inputs

    return data


# ============================================================
# GEMINI CLASSIFICATION NODE
# ============================================================

def classify_request(state: CoordinatorState):

    if not GOOGLE_API_KEY:
        raise RuntimeError(
            "GOOGLE_API_KEY is missing. "
            "Please add it to the backend .env file."
        )

    user_request = state.get("user_request", "").strip()

    if not user_request:
        raise ValueError("The user request cannot be empty.")

    llm = ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        temperature=0,
        google_api_key=GOOGLE_API_KEY,
        max_retries=2,
    )

    structured_llm = llm.with_structured_output(
        RouteDecision
    )

    today = date.today().isoformat()

    prompt = f"""
You are the AI request-classification component of GeoGuard.

GeoGuard is a multi-agent satellite imagery and environmental
monitoring system.

Today's date is {today}.

Your task is to understand the user's request and select
exactly ONE appropriate intent.

AVAILABLE INTENTS:

1. satellite_search

Select this when the user wants to find Sentinel-2 satellite
catalogue products for a geographical area and date range.

The Satellite Data Agent searches the Copernicus catalogue.

It retrieves satellite product metadata. It does not
automatically download satellite imagery.

A satellite search requires:
- Bounding box
- Start date
- End date

2. land_use

Select this when the user wants to classify one uploaded
satellite or aerial image into a land-use category.

The Land-use Classification Agent uses an image classification
model to predict categories such as:

- Annual Crop
- Forest
- Herbaceous Vegetation
- Highway
- Industrial
- Pasture
- Permanent Crop
- Residential
- River
- Sea Lake

It performs image-level classification, not pixel-level
segmentation.

An uploaded image is required.

3. change_detection

Select this when the user wants to compare two satellite images
of the same geographical area from different dates.

The Change Detection Agent compares two compatible
multiband GeoTIFF images and produces a change mask.

It requires:
- First satellite image
- Second satellite image

The images must have compatible dimensions, coordinate
reference systems, and spatial alignment.

The system does not determine the cause of a detected change.

4. unclear

Select this when the request does not match any of the
three supported tasks or the intended task cannot be understood.

IMPORTANT CLASSIFICATION RULES:

- Always select the most appropriate intent when the task
  is recognizable, even if some information is missing.
- Do not select unclear only because required information
  has not been supplied.
- Never invent coordinates, dates, bounding boxes, or locations.
- Never convert a place name into coordinates.
- Extract a bounding box only if the user explicitly provides
  all four bounding box coordinates.
- Bounding box order must be:
  [minimum longitude, minimum latitude,
   maximum longitude, maximum latitude].
- Extract dates only when explicitly supplied by the user.
- Use YYYY-MM-DD format for extracted dates.
- Do not assume that a date range was supplied when it was not.
- For satellite search, list missing bounding box and dates
  in required_inputs.
- For land-use classification, an uploaded image is required.
- For change detection, two compatible images are required.
- Keep the explanation short and understandable.
- If the request is unclear, provide a short clarification question.
- Do not claim that catalogue search downloads satellite imagery.
- Do not claim that land-use classification performs segmentation.
- Do not claim that change detection identifies the cause of changes.

USER REQUEST:

{user_request}
"""

    try:
        decision = structured_llm.invoke(prompt)

        if not isinstance(decision, RouteDecision):
            decision = RouteDecision.model_validate(decision)

        validated_decision = normalize_decision(decision)

        return {
            "decision": validated_decision
        }

    except ValidationError as error:
        raise RuntimeError(
            f"Gemini returned an invalid routing decision: {error}"
        ) from error

    except Exception as error:
        raise RuntimeError(
            "The AI request classifier could not process the request. "
            f"Check your Gemini API configuration and connection. "
            f"Details: {str(error)}"
        ) from error


# ============================================================
# ROUTING NODE
# ============================================================

def route_request(state: CoordinatorState):

    decision = state.get("decision", {})

    intent = decision.get("intent", "unclear")

    agent_map = {
        "satellite_search": "Satellite Data Agent",
        "land_use": "Land-use Classification Agent",
        "change_detection": "Change Detection Agent",
        "unclear": "Coordinator Agent"
    }

    selected_agent = agent_map.get(
        intent,
        "Coordinator Agent"
    )

    routing = {
        "selected_agent": selected_agent,
        "intent": intent,
        "confidence": decision.get("confidence", 0)
    }

    return {
        "routing": routing
    }


# ============================================================
# BUILD LANGGRAPH WORKFLOW
# ============================================================

workflow = StateGraph(CoordinatorState)

workflow.add_node(
    "classify_request",
    classify_request
)

workflow.add_node(
    "route_request",
    route_request
)

workflow.set_entry_point("classify_request")

workflow.add_edge(
    "classify_request",
    "route_request"
)

workflow.add_edge(
    "route_request",
    END
)

coordinator_graph = workflow.compile()


# ============================================================
# PUBLIC FUNCTION USED BY FASTAPI
# ============================================================

def process_user_request(user_request: str):

    if not user_request or not user_request.strip():
        raise ValueError("Please provide a request.")

    cleaned_request = user_request.strip()

    result = coordinator_graph.invoke({
        "user_request": cleaned_request
    })

    return {
        "user_request": cleaned_request,
        "decision": result["decision"],
        "routing": result["routing"]
    }
