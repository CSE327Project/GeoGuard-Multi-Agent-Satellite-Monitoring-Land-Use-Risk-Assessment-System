
from pathlib import Path
from io import BytesIO

import torch
import torch.nn as nn

from torchvision import models, transforms
from PIL import Image, UnidentifiedImageError

from fastapi import (
    FastAPI,
    UploadFile,
    File,
    HTTPException
)

from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool


# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[2]

MODEL_PATH = (
    BASE_DIR
    / "models"
    / "geoguard_eurosat_resnet18_best.pth"
)

CLASS_NAMES = [
    "AnnualCrop",
    "Forest",
    "HerbaceousVegetation",
    "Highway",
    "Industrial",
    "Pasture",
    "PermanentCrop",
    "Residential",
    "River",
    "SeaLake",
]

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)

MAX_FILE_SIZE = 10 * 1024 * 1024

ALLOWED_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/tiff"
}


# ============================================================
# 2. IMAGE PREPROCESSING
# ============================================================

transform = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])


# ============================================================
# 3. MODEL LOADING
# ============================================================

def load_model():

    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            f"Model checkpoint not found: {MODEL_PATH}"
        )

    model = models.resnet18(weights=None)

    model.fc = nn.Linear(
        model.fc.in_features,
        len(CLASS_NAMES)
    )

    try:
        checkpoint = torch.load(
            MODEL_PATH,
            map_location=DEVICE,
            weights_only=True
        )
    except TypeError:
        # Compatibility with older PyTorch versions.
        checkpoint = torch.load(
            MODEL_PATH,
            map_location=DEVICE
        )

    if isinstance(checkpoint, dict):

        if "model_state_dict" in checkpoint:
            state_dict = checkpoint["model_state_dict"]

        elif "state_dict" in checkpoint:
            state_dict = checkpoint["state_dict"]

        else:
            state_dict = checkpoint

    else:
        state_dict = checkpoint

    if not isinstance(state_dict, dict):
        raise ValueError(
            "Invalid model checkpoint format."
        )

    # Support checkpoints saved using DataParallel.
    cleaned_state_dict = {}

    for key, value in state_dict.items():

        if key.startswith("module."):
            key = key.replace("module.", "", 1)

        cleaned_state_dict[key] = value

    model.load_state_dict(
        cleaned_state_dict,
        strict=True
    )

    model.to(DEVICE)
    model.eval()

    return model


# Load once when the application starts.
try:
    model = load_model()
    MODEL_LOADED = True

except Exception as error:
    model = None
    MODEL_LOADED = False
    MODEL_LOAD_ERROR = str(error)


# ============================================================
# 4. FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="GeoGuard Land-use Classification Agent",
    description=(
        "EuroSAT ResNet18-based satellite and aerial "
        "image classification service."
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
# 5. COMMON HELPERS
# ============================================================

def ensure_model_loaded():

    if not MODEL_LOADED or model is None:

        raise HTTPException(
            status_code=503,
            detail=(
                "Land-use model is not available. "
                "Check the model checkpoint at: "
                f"{MODEL_PATH}"
            )
        )


async def read_image_upload(file: UploadFile):

    content = await file.read(MAX_FILE_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded image is empty."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image must be smaller than 10 MB."
        )

    return content


def perform_prediction(image_bytes: bytes):

    try:

        image = Image.open(
            BytesIO(image_bytes)
        )

        image.verify()

        # Reopen after verification.
        image = Image.open(
            BytesIO(image_bytes)
        ).convert("RGB")

        original_width, original_height = image.size

        image_tensor = transform(image).unsqueeze(0)
        image_tensor = image_tensor.to(DEVICE)

        with torch.inference_mode():

            outputs = model(image_tensor)

            probabilities = torch.softmax(
                outputs,
                dim=1
            )[0]

            top_values, top_indices = torch.topk(
                probabilities,
                k=3
            )

        predicted_index = top_indices[0].item()

        top_predictions = []

        for score, index in zip(
            top_values,
            top_indices
        ):

            top_predictions.append({
                "class": CLASS_NAMES[index.item()],
                "confidence": round(
                    score.item() * 100,
                    2
                )
            })

        return {
            "agent": "Land-use Classification Agent",
            "status": "completed",
            "model": "EuroSAT ResNet18",
            "prediction": CLASS_NAMES[predicted_index],
            "confidence": round(
                probabilities[predicted_index].item() * 100,
                2
            ),
            "top_3_predictions": top_predictions,
            "image_size": {
                "width": original_width,
                "height": original_height
            },
            "device": str(DEVICE),
            "note": (
                "Image-level classification only. "
                "This model does not perform pixel-level "
                "segmentation. Predictions should be "
                "validated before operational use."
            )
        }

    except (
        UnidentifiedImageError,
        OSError,
        ValueError
    ) as error:

        raise HTTPException(
            status_code=400,
            detail=f"Invalid or unsupported image: {str(error)}"
        )

    except HTTPException:
        raise

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Prediction failed: {str(error)}"
        )


# ============================================================
# 6. HOME ENDPOINT
# ============================================================

@app.get("/")
def home():

    return {
        "project": "GeoGuard",
        "agent": "Land-use Classification Agent",
        "status": "running",
        "model": "EuroSAT ResNet18",
        "model_loaded": MODEL_LOADED
    }


# ============================================================
# 7. HEALTH CHECK
# ============================================================

@app.get("/health")
def health():

    if not MODEL_LOADED:

        return {
            "status": "unhealthy",
            "model_loaded": False,
            "device": str(DEVICE),
            "error": MODEL_LOAD_ERROR
        }

    return {
        "status": "healthy",
        "model_loaded": True,
        "device": str(DEVICE)
    }


# ============================================================
# 8. AGENT INFORMATION
# ============================================================

@app.get("/agent/info")
def agent_info():

    return {
        "agent_name": "Land-use Classification Agent",
        "model": "ResNet18",
        "dataset": "EuroSAT",
        "classes": CLASS_NAMES,
        "number_of_classes": len(CLASS_NAMES),
        "device": str(DEVICE),
        "model_loaded": MODEL_LOADED,
        "supported_formats": [
            "JPG",
            "JPEG",
            "PNG",
            "WEBP",
            "TIFF"
        ],
        "task": "Image-level classification"
    }


# ============================================================
# 9. LAND-USE PREDICTION
# ============================================================

@app.post("/agents/land-use/predict")
async def predict_land_use(
    file: UploadFile = File(...)
):

    ensure_model_loaded()

    if file.content_type not in ALLOWED_TYPES:

        raise HTTPException(
            status_code=400,
            detail=(
                "Upload a JPG, PNG, WEBP, "
                "or TIFF image."
            )
        )

    image_bytes = await read_image_upload(file)

    result = await run_in_threadpool(
        perform_prediction,
        image_bytes
    )

    result["filename"] = file.filename or "satellite_image"

    return result


# ============================================================
# 10. RUN INFORMATION
# ============================================================

@app.get("/agent/status")
def agent_status():

    return {
        "agent": "Land-use Classification Agent",
        "status": (
            "ready" if MODEL_LOADED else "model_unavailable"
        ),
        "model": "EuroSAT ResNet18",
        "device": str(DEVICE)
    }
