import httpx
import pytest

PLACE = {"display_name": "Gazipur, Dhaka Division, Bangladesh"}

CHANGE = {
    "changed_percent": 6.25,
    "change_level_label": "Moderate change",
    "sensitivity": "medium",
    "before_date": "2023-01-01",
    "after_date": "2024-01-01",
    "days_between": 365,
    "alignment_label": "Good",
    "alignment_score": 0.91,
    "changed_pixels": 62500,
    "total_pixels": 1000000,
    "warnings": ["Images have different resolutions."],
}


def body(**overrides):
    data = {"title": "Test report", "location": {"lat": 23.8758, "lon": 90.4065}, "layer": "terrain"}
    data.update(overrides)
    return data


def nominatim_ok(request):
    return httpx.Response(200, json=PLACE)


def section(data, section_id):
    return next((s for s in data["sections"] if s["id"] == section_id), None)


# ------------------------------------------------------------ plain report
def test_report_has_the_default_sections_and_the_looked_up_place(client, fake_nominatim):
    requests = fake_nominatim(nominatim_ok)

    response = client.post("/api/reports", json=body())

    assert response.status_code == 200
    data = response.json()
    assert [s["id"] for s in data["sections"]] == ["summary", "map", "workflow", "next_steps", "limitations"]
    assert data["place_name"] == "Gazipur, Dhaka Division, Bangladesh"
    map_body = section(data, "map")["body"]
    assert "Latitude: 23.875800" in map_body
    assert "Nearest place: Gazipur, Dhaka Division, Bangladesh" in map_body
    assert "Selected map layer: Terrain" in map_body
    assert "Change detection: Not processed" in section(data, "workflow")["body"]
    assert data["warnings"] == []
    assert requests[0].url.params["lat"] == "23.8758"
    assert requests[0].headers["user-agent"]


def test_text_version_matches_the_sections(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    data = client.post("/api/reports", json=body()).json()

    text = data["text"]
    assert text.startswith("GEOGUARD | EARTH INTELLIGENCE\nTest report\nGenerated: ")
    assert text.endswith("END OF REPORT")
    for s in data["sections"]:
        assert f"{s['title'].upper()}\n{s['body']}" in text


def test_workflow_never_claims_models_ran(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    workflow = section(client.post("/api/reports", json=body()).json(), "workflow")["body"]

    assert "Flood assessment: Not processed" in workflow
    assert "Satellite analysis: Not processed" in workflow


def test_sections_can_be_switched_off(client, fake_nominatim):
    requests = fake_nominatim(nominatim_ok)

    data = client.post(
        "/api/reports",
        json=body(include_map=False, include_limitations=False, include_summary=False),
    ).json()

    assert [s["id"] for s in data["sections"]] == ["workflow"]
    assert data["place_name"] is None
    assert requests == []  # no place lookup when the map section is off


def test_report_with_no_sections_is_refused(client):
    response = client.post(
        "/api/reports",
        json=body(
            include_map=False,
            include_workflow=False,
            include_limitations=False,
            include_summary=False,
        ),
    )

    assert response.status_code == 422
    assert "at least one section" in response.json()["error"]


def test_change_detection_results_are_included_exactly(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    data = client.post("/api/reports", json=body(change_detection=CHANGE)).json()

    assert "Change detection: Completed" in section(data, "workflow")["body"]
    change = section(data, "change_detection")["body"]
    assert "Changed area: 6.25% of the compared image (Moderate change)" in change
    assert "Pixels that differ: 62,500 of 1,000,000" in change
    assert "Image dates: 2023-01-01 to 2024-01-01 (365 days apart)" in change
    assert "Image alignment: Good, score 0.91" in change
    assert "Warning: Images have different resolutions." in change


def test_change_section_is_left_out_with_the_workflow_section(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    data = client.post(
        "/api/reports", json=body(change_detection=CHANGE, include_workflow=False)
    ).json()

    assert section(data, "change_detection") is None


def test_place_lookup_failure_does_not_stop_the_report(client, fake_nominatim):
    fake_nominatim(lambda request: httpx.Response(503))

    response = client.post("/api/reports", json=body())

    assert response.status_code == 200
    data = response.json()
    assert data["place_name"] is None
    assert "Nearest place: Not available" in section(data, "map")["body"]
    assert any("place name" in w for w in data["warnings"])


def test_place_with_no_name_is_not_an_error(client, fake_nominatim):
    fake_nominatim(lambda request: httpx.Response(200, json={"error": "Unable to geocode"}))

    data = client.post("/api/reports", json=body(location={"lat": 0, "lon": -30})).json()

    assert data["place_name"] is None
    assert data["warnings"] == []


def test_place_lookups_are_cached(client, fake_nominatim):
    requests = fake_nominatim(nominatim_ok)

    client.post("/api/reports", json=body())
    client.post("/api/reports", json=body())

    assert len(requests) == 1


# ------------------------------------------------------------ validation
@pytest.mark.parametrize(
    "patch, field",
    [
        ({"location": {"lat": 91, "lon": 0}}, "lat"),
        ({"location": {"lat": 0, "lon": 181}}, "lon"),
        ({"location": {"lat": 0}}, "lon"),
        ({"layer": "moon"}, "layer"),
        ({"title": "x" * 121}, "title"),
        ({"title": "   "}, "title"),
        ({"change_detection": {**CHANGE, "changed_percent": 140}}, "changed_percent"),
        ({"change_detection": {**CHANGE, "sensitivity": "extreme"}}, "sensitivity"),
        ({"change_detection": {**CHANGE, "after_date": "01/02/2024"}}, "after_date"),
        ({"surprise": 1}, "surprise"),
    ],
)
def test_bad_input_is_rejected_in_the_standard_error_shape(client, patch, field):
    response = client.post("/api/reports", json=body(**patch))

    assert response.status_code == 422
    assert f"Invalid '{field}'" in response.json()["error"]


def test_title_is_tidied_to_one_line(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    data = client.post("/api/reports", json=body(title="  My\n\n  report  ")).json()

    assert data["title"] == "My report"
    assert "\nMy report\n" in data["text"]



# ------------------------------------------------------------ summary and next steps (no AI)
def test_summary_without_a_comparison(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    data = client.post("/api/reports", json=body()).json()

    summary = section(data, "summary")["body"]
    assert "monitoring point at 23.8758, 90.4065 (near Gazipur, Dhaka Division, Bangladesh)" in summary
    assert "Terrain map layer" in summary
    assert "No image comparison (change detection) was run" in summary
    assert "makes no statement about flood risk or land cover" in summary
    assert "fixed rules" in summary


def test_summary_quotes_the_real_comparison_numbers(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    summary = section(
        client.post("/api/reports", json=body(change_detection=CHANGE)).json(), "summary"
    )["body"]

    assert "dated 2023-01-01 and 2024-01-01 (365 days apart)" in summary
    assert "medium sensitivity" in summary
    assert "6.25% of the compared image differs" in summary
    assert '"moderate change"' in summary
    assert "1 warning," in summary or "1 warning, listed" in summary
    assert "not what changed or why" in summary
    assert "treated with extra caution" not in summary  # alignment was Good


def test_summary_warns_when_images_did_not_line_up(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    data = client.post(
        "/api/reports",
        json=body(change_detection={**CHANGE, "alignment_label": "Poor", "alignment_score": 0.05, "warnings": []}),
    ).json()

    assert "lined up poorly" in section(data, "summary")["body"]
    assert "same zoom and orientation" in section(data, "next_steps")["body"]


def test_next_steps_follow_the_situation(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    none = section(client.post("/api/reports", json=body()).json(), "next_steps")["body"]
    big = section(
        client.post(
            "/api/reports",
            json=body(change_detection={**CHANGE, "change_level_label": "Major change", "warnings": []}),
        ).json(),
        "next_steps",
    )["body"]
    calm = section(
        client.post(
            "/api/reports",
            json=body(change_detection={**CHANGE, "change_level_label": "Minimal change", "warnings": []}),
        ).json(),
        "next_steps",
    )["body"]

    assert "Upload two images" in none
    assert "Look at the highlighted areas" in big
    assert "Look at the highlighted areas" not in calm
    for text in (none, big, calm):
        assert "once the GeoGuard models are connected" in text


def test_summary_can_be_switched_off(client, fake_nominatim):
    fake_nominatim(nominatim_ok)

    data = client.post("/api/reports", json=body(include_summary=False)).json()

    assert [s["id"] for s in data["sections"]] == ["map", "workflow", "limitations"]


def test_report_works_with_no_internet_at_all(client, fake_nominatim):
    def offline(request):
        raise httpx.ConnectError("offline")

    fake_nominatim(offline)

    response = client.post("/api/reports", json=body(change_detection=CHANGE))

    assert response.status_code == 200
    assert section(response.json(), "summary") is not None

