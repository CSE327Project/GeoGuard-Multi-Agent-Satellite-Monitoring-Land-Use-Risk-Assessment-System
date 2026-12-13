
"""
GeoGuard Change Detection Agent
Siamese U-Net inference API for paired 13-band Sentinel-2 GeoTIFF images.

Input:
    date1: 13-band GeoTIFF
    date2: 13-band GeoTIFF

Both images must have:
    - Exactly 13 bands
    - Matching dimensions
    - Matching CRS and geospatial transform
    - The same band order used during model training
"""

from io import BytesIO
from pathlib import Path

import numpy as np
import rasterio
import torch
import torch.nn as nn
import torch.nn.functional as F

from fastapi import (
    FastAPI,
    File,
    HTTPException,
    UploadFile,
    Query
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from PIL import Image


# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[2]

MODEL_PATH = (
    BASE_DIR
    / "models"
    / "geoguard_siamese_unet_oscd.pth"
)

BANDS = [
    "B01", "B02", "B03", "B04", "B05",
    "B06", "B07", "B08", "B8A", "B09",
    "B10", "B11", "B12"
]

INPUT_CHANNELS = 13
BASE_CHANNELS = 32

PATCH_SIZE = 256
PATCH_STRIDE = 192

REFLECTANCE_SCALE = 10000.0
DEFAULT_THRESHOLD = 0.5

MAX_UPLOAD_BYTES = 150 * 1024 * 1024

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)


# ============================================================
# 2. MODEL ARCHITECTURE
# Must match the training architecture exactly.
# ============================================================

class ConvBlock(nn.Module):

    def __init__(self, in_channels, out_channels):

        super().__init__()

        self.block = nn.Sequential(

            nn.Conv2d(
                in_channels,
                out_channels,
                kernel_size=3,
                padding=1,
                bias=False
            ),

            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True),

            nn.Conv2d(
                out_channels,
                out_channels,
                kernel_size=3,
                padding=1,
                bias=False
            ),

            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True)
        )

    def forward(self, x):

        return self.block(x)


class SharedEncoder(nn.Module):

    def __init__(self, in_channels=13, base=32):

        super().__init__()

        self.enc1 = ConvBlock(in_channels, base)
        self.enc2 = ConvBlock(base, base * 2)
        self.enc3 = ConvBlock(base * 2, base * 4)
        self.enc4 = ConvBlock(base * 4, base * 8)

        self.pool = nn.MaxPool2d(2)

    def forward(self, x):

        f1 = self.enc1(x)
        f2 = self.enc2(self.pool(f1))
        f3 = self.enc3(self.pool(f2))
        f4 = self.enc4(self.pool(f3))

        return f1, f2, f3, f4


class SiameseUNet(nn.Module):

    def __init__(self, in_channels=13, base=32):

        super().__init__()

        self.encoder = SharedEncoder(
            in_channels,
            base
        )

        self.dec3 = ConvBlock(
            base * 8 + base * 4,
            base * 4
        )

        self.dec2 = ConvBlock(
            base * 4 + base * 2,
            base * 2
        )

        self.dec1 = ConvBlock(
            base * 2 + base,
            base
        )

        self.output = nn.Conv2d(
            base,
            1,
            kernel_size=1
        )

    @staticmethod
    def difference(a, b):

        return torch.abs(a - b)

    @staticmethod
    def upsample_to(x, reference):

        return F.interpolate(
            x,
            size=reference.shape[-2:],
            mode="bilinear",
            align_corners=False
        )

    def forward(self, date1, date2):

        a1, a2, a3, a4 = self.encoder(date1)
        b1, b2, b3, b4 = self.encoder(date2)

        d1 = self.difference(a1, b1)
        d2 = self.difference(a2, b2)
        d3 = self.difference(a3, b3)
        d4 = self.difference(a4, b4)

        x = self.upsample_to(d4, d3)
        x = self.dec3(torch.cat([x, d3], dim=1))

        x = self.upsample_to(x, d2)
        x = self.dec2(torch.cat([x, d2], dim=1))

        x = self.upsample_to(x, d1)
        x = self.dec1(torch.cat([x, d1], dim=1))

        return self.output(x)


# ============================================================
# 3. LOAD TRAINED MODEL
# ============================================================

def load_checkpoint():

    if not MODEL_PATH.is_file():

        raise FileNotFoundError(
            f"Trained model not found: {MODEL_PATH}"
        )

    try:

        checkpoint = torch.load(
            MODEL_PATH,
            map_location=DEVICE,
            weights_only=True
        )

    except TypeError:

        checkpoint = torch.load(
            MODEL_PATH,
            map_location=DEVICE
        )

    if not isinstance(checkpoint, dict):

        raise RuntimeError(
            "Invalid checkpoint format."
        )

    if "model_state_dict" not in checkpoint:

        raise RuntimeError(
            "Checkpoint does not contain model_state_dict."
        )

    if checkpoint.get("architecture") != "SiameseUNet":

        raise RuntimeError(
            "Checkpoint architecture is not SiameseUNet."
        )

    if checkpoint.get("bands") != BANDS:

        raise RuntimeError(
            "Checkpoint band order does not match inference band order."
        )

    model_instance = SiameseUNet(
        in_channels=INPUT_CHANNELS,
        base=BASE_CHANNELS
    )

    model_instance.load_state_dict(
        checkpoint["model_state_dict"],
        strict=True
    )

    model_instance.to(DEVICE)
    model_instance.eval()

    return model_instance, checkpoint


# Load model once during application startup.

model = None
checkpoint_info = None
model_load_error = None

try:

    model, checkpoint_info = load_checkpoint()

    print(
        f"GeoGuard Change Detection model loaded on {DEVICE}."
    )

except Exception as exc:

    model_load_error = str(exc)

    print(
        f"Change Detection model loading failed: {exc}"
    )


# ============================================================
# 4. FASTAPI APPLICATION
# ============================================================

app = FastAPI(

    title="GeoGuard Change Detection Agent",

    description=(
        "Detects changes between two 13-band Sentinel-2 "
        "satellite GeoTIFF images using a trained Siamese U-Net."
    ),

    version="2.0.0"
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
# 5. MODEL AVAILABILITY
# ============================================================

def ensure_model_loaded():

    if model is None:

        raise HTTPException(
            status_code=503,
            detail=(
                "Change Detection model is unavailable. "
                f"Model loading error: {model_load_error}"
            )
        )


# ============================================================
# 6. INPUT VALIDATION
# ============================================================

async def read_upload(upload: UploadFile):

    content = await upload.read(
        MAX_UPLOAD_BYTES + 1
    )

    if not content:

        raise HTTPException(
            status_code=400,
            detail=f"{upload.filename or 'Uploaded file'} is empty."
        )

    if len(content) > MAX_UPLOAD_BYTES:

        raise HTTPException(
            status_code=413,
            detail=(
                "Each uploaded image must be "
                "smaller than 150 MB."
            )
        )

    return content


def validate_raster_filename(filename):

    if Path(filename).suffix.lower() not in {
        ".tif",
        ".tiff"
    }:

        raise HTTPException(
            status_code=400,
            detail=(
                f"{filename} must be a .tif or .tiff GeoTIFF."
            )
        )


def read_multiband_geotiff(content, filename):

    try:

        with rasterio.MemoryFile(content) as memfile:

            with memfile.open() as src:

                if src.count != INPUT_CHANNELS:

                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"{filename} contains {src.count} bands. "
                            f"The model requires exactly {INPUT_CHANNELS} "
                            f"bands in this order: {', '.join(BANDS)}."
                        )
                    )

                image = src.read().astype(np.float32)

                metadata = {
                    "height": src.height,
                    "width": src.width,
                    "crs": src.crs,
                    "transform": src.transform
                }

    except HTTPException:
        raise

    except Exception as exc:

        raise HTTPException(
            status_code=400,
            detail=(
                f"Could not read {filename} as a GeoTIFF: {str(exc)}"
            )
        )

    image = np.transpose(
        image,
        (1, 2, 0)
    )

    image = np.nan_to_num(
        image,
        nan=0.0,
        posinf=0.0,
        neginf=0.0
    )

    image = np.clip(
        image / REFLECTANCE_SCALE,
        0.0,
        1.0
    ).astype(np.float32)

    return image, metadata


# ============================================================
# 7. TILE GENERATION
# ============================================================

def tile_starts(length):

    if length <= PATCH_SIZE:

        return [0]

    starts = list(
        range(
            0,
            length - PATCH_SIZE + 1,
            PATCH_STRIDE
        )
    )

    final_start = length - PATCH_SIZE

    if starts[-1] != final_start:

        starts.append(final_start)

    return starts


# ============================================================
# 8. SIAMESE U-NET INFERENCE
# ============================================================

@torch.inference_mode()
def predict_change(
    image1,
    image2,
    threshold=DEFAULT_THRESHOLD
):

    height, width, channels = image1.shape

    if channels != INPUT_CHANNELS:

        raise ValueError(
            "Input must contain exactly 13 bands."
        )

    probability_sum = np.zeros(
        (height, width),
        dtype=np.float32
    )

    weight_sum = np.zeros(
        (height, width),
        dtype=np.float32
    )

    ys = tile_starts(height)
    xs = tile_starts(width)

    for y in ys:

        for x in xs:

            y2 = min(
                y + PATCH_SIZE,
                height
            )

            x2 = min(
                x + PATCH_SIZE,
                width
            )

            tile1 = image1[y:y2, x:x2, :]
            tile2 = image2[y:y2, x:x2, :]

            pad_h = PATCH_SIZE - tile1.shape[0]
            pad_w = PATCH_SIZE - tile1.shape[1]

            if pad_h > 0 or pad_w > 0:

                tile1 = np.pad(
                    tile1,
                    (
                        (0, pad_h),
                        (0, pad_w),
                        (0, 0)
                    ),
                    mode="constant"
                )

                tile2 = np.pad(
                    tile2,
                    (
                        (0, pad_h),
                        (0, pad_w),
                        (0, 0)
                    ),
                    mode="constant"
                )

            tensor1 = torch.from_numpy(
                np.ascontiguousarray(
                    tile1.transpose(2, 0, 1)
                )
            ).unsqueeze(0).to(DEVICE)

            tensor2 = torch.from_numpy(
                np.ascontiguousarray(
                    tile2.transpose(2, 0, 1)
                )
            ).unsqueeze(0).to(DEVICE)

            logits = model(
                tensor1,
                tensor2
            )

            probabilities = torch.sigmoid(logits)

            probabilities = (
                probabilities[0, 0]
                .cpu()
                .numpy()
            )

            valid_h = y2 - y
            valid_w = x2 - x

            probability_sum[y:y2, x:x2] += (
                probabilities[:valid_h, :valid_w]
            )

            weight_sum[y:y2, x:x2] += 1.0

    averaged = (
        probability_sum /
        np.maximum(weight_sum, 1.0)
    )

    binary_mask = (
        averaged >= threshold
    ).astype(np.uint8)

    return binary_mask, averaged


# ============================================================
# 9. HOME
# ============================================================

@app.get("/")
def root():

    return {

        "project": "GeoGuard",

        "agent": "Change Detection Agent",

        "status": (
            "running" if model is not None
            else "model_unavailable"
        ),

        "model": "Siamese U-Net",

        "model_loaded": model is not None,

        "documentation": "/docs"
    }


# ============================================================
# 10. HEALTH CHECK
# ============================================================

@app.get("/health")
def health():

    return {

        "status": (
            "healthy" if model is not None
            else "unhealthy"
        ),

        "model_loaded": model is not None,

        "device": str(DEVICE),

        "model_path": str(MODEL_PATH),

        "error": model_load_error
    }


# ============================================================
# 11. AGENT INFORMATION
# ============================================================

@app.get("/agent/info")
def agent_info():

    return {

        "agent_name": "Change Detection Agent",

        "model": "Siamese U-Net",

        "dataset": "OSCD",

        "input_bands": BANDS,

        "input_channels": INPUT_CHANNELS,

        "patch_size": PATCH_SIZE,

        "patch_stride": PATCH_STRIDE,

        "device": str(DEVICE),

        "model_loaded": model is not None,

        "best_validation_f1": (
            checkpoint_info.get("best_validation_f1")
            if checkpoint_info else None
        ),

        "status": (
            "ready" if model is not None
            else "unavailable"
        )
    }


# ============================================================
# 12. CHANGE DETECTION PREDICTION
# ============================================================

@app.post("/agents/change-detection/predict")
async def change_detection_predict(

    date1: UploadFile = File(...),

    date2: UploadFile = File(...),

    threshold: float = Query(
        DEFAULT_THRESHOLD,
        gt=0,
        lt=1
    )
):

    ensure_model_loaded()

    filename1 = date1.filename or "date1.tif"
    filename2 = date2.filename or "date2.tif"

    validate_raster_filename(filename1)
    validate_raster_filename(filename2)

    content1 = await read_upload(date1)
    content2 = await read_upload(date2)

    image1, metadata1 = read_multiband_geotiff(
        content1,
        filename1
    )

    image2, metadata2 = read_multiband_geotiff(
        content2,
        filename2
    )

    # --------------------------------------------------------
    # CHECK DIMENSIONS
    # --------------------------------------------------------

    if (
        metadata1["height"],
        metadata1["width"]
    ) != (
        metadata2["height"],
        metadata2["width"]
    ):

        raise HTTPException(
            status_code=400,
            detail=(
                "The two images must have identical dimensions. "
                f"Date 1: {metadata1['height']}x{metadata1['width']}; "
                f"Date 2: {metadata2['height']}x{metadata2['width']}."
            )
        )

    # --------------------------------------------------------
    # CHECK GEOGRAPHICAL ALIGNMENT
    # --------------------------------------------------------

    if metadata1["crs"] != metadata2["crs"]:

        raise HTTPException(
            status_code=400,
            detail=(
                "The two images must use the same coordinate "
                "reference system (CRS)."
            )
        )

    if metadata1["transform"] != metadata2["transform"]:

        raise HTTPException(
            status_code=400,
            detail=(
                "The two images must have matching geospatial "
                "transforms and pixel alignment. Reproject and "
                "align the images before uploading."
            )
        )

    # --------------------------------------------------------
    # RUN MODEL INFERENCE
    # --------------------------------------------------------

    try:

        mask, probabilities = await run_in_threadpool(
            predict_change,
            image1,
            image2,
            threshold
        )

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=f"Change detection prediction failed: {str(exc)}"
        )

    # --------------------------------------------------------
    # CALCULATE CHANGE STATISTICS
    # --------------------------------------------------------

    changed_pixels = int(mask.sum())

    total_pixels = int(mask.size)

    changed_percentage = (
        changed_pixels / total_pixels
    ) * 100.0

    mean_probability = float(
        probabilities.mean()
    )

    # --------------------------------------------------------
    # GENERATE CHANGE MASK
    # --------------------------------------------------------

    mask_image = Image.fromarray(
        mask * 255
    )

    output = BytesIO()

    mask_image.save(
        output,
        format="PNG"
    )

    output.seek(0)

    # --------------------------------------------------------
    # RETURN IMAGE AND METADATA
    # --------------------------------------------------------

    return StreamingResponse(

        output,

        media_type="image/png",

        headers={

            "Content-Disposition": (
                'attachment; filename="geoguard_change_mask.png"'
            ),

            "X-Intent": "change_detection",

            "X-Status": "completed",

            "X-Changed-Pixels": str(changed_pixels),

            "X-Total-Pixels": str(total_pixels),

            "X-Changed-Percentage": (
                f"{changed_percentage:.4f}"
            ),

            "X-Image-Height": str(metadata1["height"]),

            "X-Image-Width": str(metadata1["width"]),

            "X-Threshold": str(threshold),

            "X-Mean-Probability": (
                f"{mean_probability:.6f}"
            ),

            "X-Model": "GeoGuard Siamese U-Net"
        }
    )


# ============================================================
# 13. AGENT STATUS
# ============================================================

@app.get("/agent/status")
def agent_status():

    return {

        "agent": "Change Detection Agent",

        "status": (
            "ready" if model is not None
            else "model_unavailable"
        ),

        "model": "Siamese U-Net",

        "device": str(DEVICE),

        "checkpoint": str(MODEL_PATH)
    }
