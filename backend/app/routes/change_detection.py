import os

from fastapi import APIRouter, File, Form, UploadFile
from starlette.concurrency import run_in_threadpool

from app.errors import ApiError
from app.models.change_detection import ChangeDetectionResponse
from app.services import change_detection as service

router = APIRouter(prefix="/api", tags=["change-detection"])


def _display_name(upload: UploadFile) -> str:
    # Only the file name, never a path from the client; capped for the response.
    return os.path.basename((upload.filename or "image").replace("\\", "/"))[:120]


@router.post("/change-detection", response_model=ChangeDetectionResponse)
async def change_detection(
    before: UploadFile | None = File(None, description="Earlier image (JPG or PNG)"),
    after: UploadFile | None = File(None, description="Later image (JPG or PNG)"),
    before_date: str | None = Form(None, description="Earlier date, YYYY-MM-DD (optional)"),
    after_date: str | None = Form(None, description="Later date, YYYY-MM-DD (optional)"),
    sensitivity: str = Form("medium", description="low, medium or high"),
):
    """Compare two images of the same area and highlight where they differ."""
    # Cheap checks first, so bad input never costs an image decode.
    if before is None or after is None or not before.filename or not after.filename:
        raise ApiError("Upload both the earlier and later images.", 422)
    sensitivity = service.validate_sensitivity(sensitivity)
    first_date = service.parse_date(before_date, "earlier")
    second_date = service.parse_date(after_date, "later")
    days_between = service.validate_dates(first_date, second_date)

    before_bytes = await service.read_upload(before, "earlier")
    after_bytes = await service.read_upload(after, "later")

    return await run_in_threadpool(
        service.analyze,
        before_bytes,
        after_bytes,
        _display_name(before),
        _display_name(after),
        sensitivity,
        first_date,
        second_date,
        days_between,
    )
