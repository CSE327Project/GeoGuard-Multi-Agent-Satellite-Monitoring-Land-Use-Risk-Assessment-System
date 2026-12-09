import base64
import io
import random
from datetime import date, timedelta

import pytest
from PIL import Image, ImageDraw

from app.services import change_detection as service

URL = "/api/change-detection"


# ------------------------------------------------------------------ helpers


def scene(size=(400, 300)):
    """A small made-up landscape with some structure (field, buildings, river)."""
    image = Image.new("RGB", size, (60, 120, 60))
    draw = ImageDraw.Draw(image)
    for x in range(0, size[0], 50):
        draw.rectangle([x, 20, x + 20, 60], fill=(110, 110, 120))
    draw.rectangle([0, 200, size[0], 230], fill=(40, 80, 160))
    return image


def with_block(image, box=(100, 100, 199, 199), color=(200, 180, 120)):
    image = image.copy()
    ImageDraw.Draw(image).rectangle(list(box), fill=color)
    return image


def noise(seed, size=(160, 120)):
    rng = random.Random(seed)
    return Image.frombytes(
        "RGB", size, bytes(rng.randrange(256) for _ in range(size[0] * size[1] * 3))
    )


def encode(image, fmt="PNG", **options):
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **options)
    return buffer.getvalue()


def post(client, before, after, **data):
    """POST two PIL images (or ready-made bytes) to the endpoint."""
    files = {}
    if before is not None:
        content = before if isinstance(before, bytes) else encode(before)
        files["before"] = ("before.png", content, "image/png")
    if after is not None:
        content = after if isinstance(after, bytes) else encode(after)
        files["after"] = ("after.png", content, "image/png")
    return client.post(URL, files=files or None, data=data)


def overlay_of(body):
    prefix = "data:image/png;base64,"
    assert body["overlay"].startswith(prefix)
    return Image.open(io.BytesIO(base64.b64decode(body["overlay"][len(prefix):])))


def error_of(response):
    assert set(response.json()) == {"error"}
    return response.json()["error"]


# ------------------------------------------------------------------ results


def test_identical_images_show_no_change(client):
    response = post(client, scene(), scene())

    assert response.status_code == 200
    body = response.json()
    assert body["method"] == "pixel-difference"
    assert body["changed_pixels"] == 0
    assert body["changed_percent"] == 0
    assert body["change_level"] == "minimal"
    assert body["alignment"] == {"score": 1.0, "label": "good"}
    assert body["warnings"] == []
    assert body["working_size"] == {"width": 400, "height": 300}
    assert body["total_pixels"] == 400 * 300
    assert "not a land-cover analysis" in body["disclaimer"]
    # Nothing changed, so the overlay is completely transparent.
    assert overlay_of(body).getchannel("A").getbbox() is None


def test_a_changed_block_is_measured_and_located(client):
    before = scene()
    after = with_block(before)  # 100 x 100 of a 400 x 300 picture = 8.33 %

    response = post(client, before, after)

    body = response.json()
    assert response.status_code == 200
    assert body["changed_percent"] == pytest.approx(100 * 100 / (400 * 300) * 100, abs=1.0)
    assert body["changed_pixels"] == pytest.approx(10000, rel=0.1)
    assert body["change_level"] == "moderate"
    assert body["change_level_label"] == "Moderate change"

    overlay = overlay_of(body)
    assert overlay.mode == "RGBA"
    assert overlay.size == (400, 300)
    # The red area sits exactly on the changed block and nowhere else.
    assert overlay.getchannel("A").getbbox() == (100, 100, 200, 200)
    red, green, blue, alpha = overlay.getpixel((150, 150))
    assert red > 200 and green < 100 and blue < 100 and 0 < alpha < 255
    assert overlay.getpixel((10, 10)) == (0, 0, 0, 0)


def test_response_echoes_names_sizes_and_dates(client):
    response = post(
        client,
        scene(),
        scene(),
        before_date="2023-01-01",
        after_date="2024-01-01",
    )

    body = response.json()
    assert body["before"] == {
        "filename": "before.png",
        "width": 400,
        "height": 300,
        "date": "2023-01-01",
    }
    assert body["after"]["filename"] == "after.png"
    assert body["after"]["date"] == "2024-01-01"
    assert body["days_between"] == 365
    assert body["sensitivity"] == "medium"


def test_the_later_image_may_have_a_different_resolution(client):
    before = scene((400, 300))
    after = before.resize((800, 600), Image.Resampling.BICUBIC)  # same landscape, twice the pixels

    response = post(client, before, after)

    assert response.status_code == 200
    assert response.json()["changed_percent"] < 1
    assert response.json()["working_size"] == {"width": 400, "height": 300}


def test_big_images_are_shrunk_to_the_working_size(client):
    big = scene((2000, 1500))

    response = post(client, big, big)

    body = response.json()
    assert response.status_code == 200
    assert body["working_size"] == {"width": 1024, "height": 768}
    assert body["before"]["width"] == 2000  # the report keeps the original size
    assert overlay_of(body).size == (1024, 768)


def test_jpeg_files_work_and_compression_noise_is_not_change(client):
    before = encode(scene(), "JPEG", quality=70)
    after = encode(scene(), "JPEG", quality=90)

    response = post(client, before, after)

    assert response.status_code == 200
    assert response.json()["changed_percent"] < 1


@pytest.mark.parametrize("mode", ["L", "RGBA", "P"])
def test_other_colour_modes_are_accepted(client, mode):
    picture = scene().convert(mode)

    response = post(client, picture, picture)

    assert response.status_code == 200
    assert response.json()["changed_percent"] == 0


def test_a_phone_photo_rotation_flag_is_respected(client):
    exif = Image.Exif()
    exif[0x0112] = 6  # "rotate 90 degrees" (what a portrait phone photo carries)
    rotated = encode(scene((400, 300)), "JPEG", exif=exif)
    upright = scene((300, 400))

    response = post(client, rotated, upright)

    assert response.status_code == 200
    assert response.json()["before"]["width"] == 300
    assert response.json()["before"]["height"] == 400


def test_only_the_file_name_is_reported_not_a_client_path(client):
    response = client.post(
        URL,
        files={
            "before": ("C:\\Users\\me\\secret\\before.png", encode(scene()), "image/png"),
            "after": ("../../etc/after.png", encode(scene()), "image/png"),
        },
    )

    assert response.json()["before"]["filename"] == "before.png"
    assert response.json()["after"]["filename"] == "after.png"


# ------------------------------------------------------------------ shape and similarity


def test_very_different_shapes_are_refused(client):
    response = post(client, scene((400, 300)), scene((300, 400)))

    assert response.status_code == 422
    assert "different shapes" in error_of(response)


def test_slightly_different_shapes_are_accepted_with_a_warning(client):
    response = post(client, scene((400, 300)), scene((400, 280)))

    assert response.status_code == 200
    assert any("proportions" in w for w in response.json()["warnings"])


def test_unrelated_pictures_get_a_poor_alignment_warning(client):
    response = post(client, noise(1), noise(2))

    body = response.json()
    assert response.status_code == 200
    assert body["alignment"]["label"] == "poor"
    assert any("may not show the same place" in w for w in body["warnings"])


def test_plain_single_colour_images_do_not_crash(client):
    flat = Image.new("RGB", (100, 100), (90, 90, 90))

    response = post(client, flat, flat)

    assert response.status_code == 200
    assert response.json()["alignment"] == {"score": None, "label": "unknown"}
    assert response.json()["changed_percent"] == 0


# ------------------------------------------------------------------ sensitivity and brightness


def test_sensitivity_changes_how_much_is_flagged(client):
    before = scene()
    after = with_block(before, color=(95, 155, 95))  # only a slight brightening

    results = {
        level: post(client, before, after, sensitivity=level).json()["changed_percent"]
        for level in ("low", "medium", "high")
    }

    assert results["low"] == 0
    assert results["low"] <= results["medium"] <= results["high"]
    assert results["high"] > 0


def test_sensitivity_is_case_insensitive(client):
    response = post(client, scene(), scene(), sensitivity=" HIGH ")

    assert response.status_code == 200
    assert response.json()["sensitivity"] == "high"


def test_an_overall_brightness_difference_is_not_counted_as_change(client):
    before = scene()
    brighter = before.point([min(255, v + 30) for v in range(256)] * 3)

    response = post(client, before, brighter, sensitivity="high")

    assert response.status_code == 200
    assert response.json()["changed_percent"] == 0


def test_a_bad_sensitivity_is_refused(client):
    response = post(client, scene(), scene(), sensitivity="extreme")

    assert response.status_code == 422
    assert error_of(response) == "Sensitivity must be low, medium or high."


# ------------------------------------------------------------------ files


@pytest.mark.parametrize("missing", ["before", "after", "both"])
def test_both_images_are_required(client, missing):
    first = None if missing in ("before", "both") else scene()
    second = None if missing in ("after", "both") else scene()

    response = post(client, first, second)

    assert response.status_code == 422
    assert error_of(response) == "Upload both the earlier and later images."


def test_a_file_that_is_not_an_image_is_refused(client):
    response = post(client, scene(), b"this is just text, not a picture")

    assert response.status_code == 422
    assert error_of(response) == (
        "The later image could not be read. Use a JPG or PNG picture."
    )


def test_a_picture_in_another_format_is_refused(client):
    gif = encode(scene(), "GIF")

    response = post(client, gif, scene())

    assert response.status_code == 422
    message = error_of(response)
    assert "earlier" in message and "GIF" in message


def test_a_cut_off_png_is_refused_cleanly(client):
    broken = encode(scene())[:300]

    response = post(client, scene(), broken)

    assert response.status_code == 422
    assert "could not be read" in error_of(response)


def test_an_empty_file_is_refused(client):
    response = post(client, scene(), b"")

    assert response.status_code == 422
    assert "empty" in error_of(response) or "could not be read" in error_of(response)


def test_a_too_small_picture_is_refused(client):
    response = post(client, Image.new("RGB", (16, 16), "green"), scene())

    assert response.status_code == 422
    assert "too small" in error_of(response)


def test_a_file_over_the_size_limit_is_refused(client, monkeypatch):
    monkeypatch.setattr(service, "MAX_UPLOAD_BYTES", 1000)

    response = post(client, noise(1), scene())

    assert response.status_code == 413
    assert "too large" in error_of(response)


def test_a_picture_with_too_many_pixels_is_refused(client, monkeypatch):
    monkeypatch.setattr(service, "MAX_PIXELS", 5000)

    response = post(client, scene(), scene())

    assert response.status_code == 413
    assert "pixels" in error_of(response)


# ------------------------------------------------------------------ dates


def test_dates_are_optional(client):
    response = post(client, scene(), scene())

    assert response.status_code == 200
    assert response.json()["before"]["date"] is None
    assert response.json()["days_between"] is None


def test_one_date_alone_is_fine(client):
    response = post(client, scene(), scene(), after_date="2024-05-01")

    assert response.status_code == 200
    assert response.json()["after"]["date"] == "2024-05-01"
    assert response.json()["days_between"] is None


def test_two_images_from_the_same_day_are_allowed(client):
    response = post(client, scene(), scene(), before_date="2024-05-01", after_date="2024-05-01")

    assert response.status_code == 200
    assert response.json()["days_between"] == 0


def test_a_later_date_before_the_earlier_one_is_refused(client):
    response = post(client, scene(), scene(), before_date="2024-05-02", after_date="2024-05-01")

    assert response.status_code == 422
    assert "must not be before" in error_of(response)


@pytest.mark.parametrize("bad", ["05/01/2024", "2024-5-1", "yesterday", "20240501", "2024-W01-1"])
def test_dates_must_be_written_year_month_day(client, bad):
    response = post(client, scene(), scene(), before_date=bad)

    assert response.status_code == 422
    assert "YYYY-MM-DD" in error_of(response)


def test_a_date_that_does_not_exist_is_refused(client):
    response = post(client, scene(), scene(), after_date="2024-02-30")

    assert response.status_code == 422
    assert "does not exist" in error_of(response)


def test_future_dates_are_refused(client):
    future = (date.today() + timedelta(days=30)).isoformat()

    response = post(client, scene(), scene(), after_date=future)

    assert response.status_code == 422
    assert "future" in error_of(response)


def test_today_is_accepted(client):
    today = date.today().isoformat()

    response = post(client, scene(), scene(), after_date=today)

    assert response.status_code == 200


def test_dates_before_satellites_existed_are_refused(client):
    response = post(client, scene(), scene(), before_date="1850-01-01")

    assert response.status_code == 422
    assert "too early" in error_of(response)


def test_a_blank_date_counts_as_not_given(client):
    response = post(client, scene(), scene(), before_date="  ", after_date="")

    assert response.status_code == 200
