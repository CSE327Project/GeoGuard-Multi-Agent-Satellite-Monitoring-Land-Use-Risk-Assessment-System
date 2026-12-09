from pydantic import BaseModel


class Size(BaseModel):
    width: int
    height: int


class ImageInfo(BaseModel):
    filename: str
    width: int
    height: int
    date: str | None = None  # YYYY-MM-DD, when the user supplied it


class Alignment(BaseModel):
    # Similarity of the two scenes from -1 to 1 (1 = same layout). None if it
    # could not be worked out, for example for a plain single-colour image.
    score: float | None
    label: str  # "good", "fair", "poor" or "unknown"


class ChangeDetectionResponse(BaseModel):
    method: str
    sensitivity: str
    before: ImageInfo
    after: ImageInfo
    days_between: int | None
    working_size: Size
    total_pixels: int
    changed_pixels: int
    changed_percent: float
    change_level: str  # minimal, minor, moderate, significant or major
    change_level_label: str
    alignment: Alignment
    warnings: list[str]
    disclaimer: str
    # PNG data URL, same shape as the earlier image: transparent everywhere
    # except the changed pixels, which are red.
    overlay: str
