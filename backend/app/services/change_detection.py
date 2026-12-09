"""Change detection between two satellite images, without any ML model.

Steps:
  1. validate both uploads (real JPG/PNG, size limits) and the optional dates
  2. bring both images to the same size (the later one is stretched to the
     earlier one's shape) and shrink them to a manageable working size
  3. even out overall brightness differences between the two dates
  4. compare pixel by pixel, keep the differences above the chosen sensitivity,
     and clean away isolated specks
  5. report the share of changed pixels and draw them as a red overlay

This is a plain pixel comparison. It does not know what changed (forest to
buildings, water to land...). Clouds, shadows, seasons and lighting differences
show up as change too, which is why the response always carries a disclaimer.
"""

import base64
import io
import re
import statistics
from datetime import date, timedelta

from PIL import (
    Image,
    ImageChops,
    ImageFilter,
    ImageOps,
    ImageStat,
    UnidentifiedImageError,
)

from app.config import (
    CHANGE_MAX_PIXELS,
    CHANGE_MAX_UPLOAD_MB,
    CHANGE_WORKING_SIDE,
)
from app.errors import ApiError
from app.models.change_detection import (
    Alignment,
    ChangeDetectionResponse,
    ImageInfo,
    Size,
)

MAX_UPLOAD_BYTES = int(CHANGE_MAX_UPLOAD_MB * 1024 * 1024)
MAX_PIXELS = CHANGE_MAX_PIXELS
WORKING_SIDE = CHANGE_WORKING_SIDE
MIN_SIDE = 32
ALLOWED_FORMATS = {"JPEG", "PNG"}

# Smallest per-pixel colour difference (0-255) that counts as a change.
SENSITIVITY_THRESHOLDS = {"low": 70, "medium": 45, "high": 28}

# Images whose shapes differ by more than this are refused; by more than the
# second value they are accepted with a warning (the later image is stretched).
ASPECT_REJECT = 0.25
ASPECT_WARN = 0.05

# Largest brightness correction applied, so a real large change (for example a
# flood) is not cancelled out by the correction.
MAX_BRIGHTNESS_SHIFT = 25

BLUR_RADIUS = 1.5
NOISE_FILTER_SIZE = 5
SIMILARITY_THUMBNAIL = 48

MIN_DATE = date(1960, 1, 1)  # first weather satellite
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

OVERLAY_COLOR = (230, 57, 70, 170)

DISCLAIMER = (
    "This is a simple pixel comparison, not a land-cover analysis. Clouds, "
    "shadows, seasons and lighting also appear as change. Use it as a first "
    "look, not as a measurement."
)

# (upper limit in percent, code, label)
CHANGE_LEVELS = [
    (1, "minimal", "Very little change"),
    (5, "minor", "Minor change"),
    (15, "moderate", "Moderate change"),
    (30, "significant", "Significant change"),
    (101, "major", "Major change"),
]


# ---------------------------------------------------------------- validation


def validate_sensitivity(value: str) -> str:
    value = value.strip().lower()
    if value not in SENSITIVITY_THRESHOLDS:
        raise ApiError("Sensitivity must be low, medium or high.", 422)
    return value


def parse_date(value: str | None, label: str) -> date | None:
    if value is None or not value.strip():
        return None
    value = value.strip()
    if not DATE_PATTERN.match(value):
        raise ApiError(
            f"The {label} date is not valid. Use the format YYYY-MM-DD.", 422
        )
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ApiError(f"The {label} date does not exist. Check the day and month.", 422)


def validate_dates(
    before: date | None, after: date | None, today: date | None = None
) -> int | None:
    """Check the two dates and return the number of days between them."""
    today = today or date.today()
    # One day of slack so a user whose local date is ahead of the server's
    # is not rejected for choosing "today".
    latest = today + timedelta(days=1)

    for label, value in (("earlier", before), ("later", after)):
        if value is None:
            continue
        if value < MIN_DATE:
            raise ApiError(
                f"The {label} date is too early. Satellite imagery starts in 1960.",
                422,
            )
        if value > latest:
            raise ApiError(f"The {label} date is in the future.", 422)

    if before and after:
        if after < before:
            raise ApiError(
                "The later image's date must not be before the earlier image's date.",
                422,
            )
        return (after - before).days
    return None


async def read_upload(upload, label: str) -> bytes:
    """Read an uploaded file, refusing a missing one or one that is too big."""
    if upload is None or not getattr(upload, "filename", ""):
        raise ApiError("Upload both the earlier and later images.", 422)
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError(
            f"The {label} image is too large. The limit is "
            f"{MAX_UPLOAD_BYTES / (1024 * 1024):g} MB per image.",
            413,
        )
    if not data:
        raise ApiError(f"The {label} image file is empty.", 422)
    return data


def decode_image(data: bytes, label: str) -> Image.Image:
    unreadable = ApiError(
        f"The {label} image could not be read. Use a JPG or PNG picture.", 422
    )
    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in ALLOWED_FORMATS:
            raise ApiError(
                f"The {label} image is a {image.format} file. Use a JPG or PNG picture.",
                422,
            )
        width, height = image.size
        if width * height > MAX_PIXELS:
            raise ApiError(
                f"The {label} image is too large ({width} x {height} pixels). "
                "Use a smaller picture.",
                413,
            )
        image.load()
        image = ImageOps.exif_transpose(image)  # honour a phone's rotation flag
    except ApiError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise unreadable

    if min(image.size) < MIN_SIDE:
        raise ApiError(
            f"The {label} image is too small. Each side must be at least {MIN_SIDE} pixels.",
            422,
        )
    return image.convert("RGB")


# ---------------------------------------------------------------- analysis


def _level(percent: float) -> tuple[str, str]:
    for limit, code, label in CHANGE_LEVELS:
        if percent < limit:
            return code, label
    return CHANGE_LEVELS[-1][1], CHANGE_LEVELS[-1][2]


def _match_brightness(reference: Image.Image, image: Image.Image) -> Image.Image:
    """Shift each colour channel of `image` towards `reference`'s average."""
    reference_means = ImageStat.Stat(reference).mean
    image_means = ImageStat.Stat(image).mean
    bands = []
    for band, wanted, actual in zip(image.split(), reference_means, image_means):
        shift = round(wanted - actual)
        shift = max(-MAX_BRIGHTNESS_SHIFT, min(MAX_BRIGHTNESS_SHIFT, shift))
        table = [max(0, min(255, value + shift)) for value in range(256)]
        bands.append(band.point(table))
    return Image.merge("RGB", bands)


def _similarity(first: Image.Image, second: Image.Image) -> Alignment:
    """How alike the overall layout of the two scenes is (Pearson correlation)."""
    size = (SIMILARITY_THUMBNAIL, SIMILARITY_THUMBNAIL)
    one = list(first.convert("L").resize(size, Image.Resampling.BOX).getdata())
    two = list(second.convert("L").resize(size, Image.Resampling.BOX).getdata())
    try:
        score = statistics.correlation(one, two)
    except statistics.StatisticsError:  # a flat, single-colour image
        return Alignment(score=None, label="unknown")
    # Deliberately generous: a real change (a flood, a new building area) lowers
    # the score too, and must not be mistaken for "a different place". Pictures
    # of unrelated places score close to 0.
    if score >= 0.5:
        label = "good"
    elif score >= 0.2:
        label = "fair"
    else:
        label = "poor"
    return Alignment(score=round(score, 3), label=label)


def _changed_mask(before: Image.Image, after: Image.Image, threshold: int) -> Image.Image:
    smooth_before = before.filter(ImageFilter.GaussianBlur(BLUR_RADIUS))
    smooth_after = after.filter(ImageFilter.GaussianBlur(BLUR_RADIUS))
    red, green, blue = ImageChops.difference(smooth_before, smooth_after).split()
    # The biggest difference in any colour channel counts for each pixel.
    strength = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    mask = strength.point([255 if v >= threshold else 0 for v in range(256)])
    return mask.filter(ImageFilter.MedianFilter(NOISE_FILTER_SIZE))


def _overlay_data_url(mask: Image.Image) -> str:
    overlay = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    overlay.paste(Image.new("RGBA", mask.size, OVERLAY_COLOR), mask=mask)
    buffer = io.BytesIO()
    overlay.save(buffer, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def analyze(
    before_bytes: bytes,
    after_bytes: bytes,
    before_name: str,
    after_name: str,
    sensitivity: str,
    before_date: date | None,
    after_date: date | None,
    days_between: int | None,
) -> ChangeDetectionResponse:
    before = decode_image(before_bytes, "earlier")
    after = decode_image(after_bytes, "later")
    warnings: list[str] = []

    before_ratio = before.width / before.height
    after_ratio = after.width / after.height
    mismatch = abs(after_ratio / before_ratio - 1)
    if mismatch > ASPECT_REJECT:
        raise ApiError(
            f"The two images have very different shapes ({before.width} x "
            f"{before.height} and {after.width} x {after.height}). Use two "
            "pictures of the same area with the same proportions.",
            422,
        )
    if mismatch > ASPECT_WARN:
        warnings.append(
            "The two images have slightly different proportions, so the later "
            "one was stretched to match the earlier one. Differences near the "
            "edges may be unreliable."
        )

    scale = min(1.0, WORKING_SIDE / max(before.size))
    work = (max(1, round(before.width * scale)), max(1, round(before.height * scale)))
    small_before = before.resize(work, Image.Resampling.LANCZOS)
    small_after = after.resize(work, Image.Resampling.LANCZOS)

    alignment = _similarity(small_before, small_after)
    if alignment.label == "poor":
        warnings.append(
            "The two images look very different overall. They may not show the "
            "same place, so the result may not be meaningful."
        )

    small_after = _match_brightness(small_before, small_after)
    mask = _changed_mask(small_before, small_after, SENSITIVITY_THRESHOLDS[sensitivity])

    total = work[0] * work[1]
    changed = mask.histogram()[255]
    percent = round(changed / total * 100, 2)
    code, label = _level(percent)

    return ChangeDetectionResponse(
        method="pixel-difference",
        sensitivity=sensitivity,
        before=ImageInfo(
            filename=before_name,
            width=before.width,
            height=before.height,
            date=before_date.isoformat() if before_date else None,
        ),
        after=ImageInfo(
            filename=after_name,
            width=after.width,
            height=after.height,
            date=after_date.isoformat() if after_date else None,
        ),
        days_between=days_between,
        working_size=Size(width=work[0], height=work[1]),
        total_pixels=total,
        changed_pixels=changed,
        changed_percent=percent,
        change_level=code,
        change_level_label=label,
        alignment=alignment,
        warnings=warnings,
        disclaimer=DISCLAIMER,
        overlay=_overlay_data_url(mask),
    )
