"""Builds the GeoGuard monitoring report from facts the backend really has.

No AI or LLM service is involved: every sentence is assembled by plain code and
fixed templates from the request, so the report can never contain invented
measurements and works offline (apart from the optional place-name lookup)."""

from datetime import datetime, timezone

from app.errors import ApiError
from app.models.report import (
    ChangeSummary,
    ReportRequest,
    ReportResponse,
    ReportSection,
)
from app.services import geocoding

LAYER_NAMES = {
    "satellite": "Satellite Imagery",
    "street": "Street Map",
    "terrain": "Terrain",
}

LIMITATIONS = [
    "Flood assessment and satellite analysis have not been run: they need the GeoGuard machine-learning models, which are not connected yet.",
    "Change detection compares two images pixel by pixel. It shows where the pictures differ, not what changed or why, and differences in lighting, season, clouds or camera angle also show up.",
    "The changed-area figure is a share of the compared image, not a measured area in square kilometres.",
    "Map imagery comes from third-party providers (Esri, OpenStreetMap, OpenTopoMap) and may be out of date.",
    "This report is a monitoring aid, not a verified environmental or engineering assessment.",
]


def _change_lines(change: ChangeSummary) -> list[str]:
    lines = [
        f"Changed area: {change.changed_percent:.2f}% of the compared image ({change.change_level_label})",
        f"Sensitivity: {change.sensitivity}",
    ]
    if change.changed_pixels is not None and change.total_pixels:
        lines.append(f"Pixels that differ: {change.changed_pixels:,} of {change.total_pixels:,}")
    if change.before_date and change.after_date:
        gap = f" ({change.days_between} days apart)" if change.days_between is not None else ""
        lines.append(f"Image dates: {change.before_date} to {change.after_date}{gap}")
    if change.alignment_label:
        score = f", score {change.alignment_score:.2f}" if change.alignment_score is not None else ""
        lines.append(f"Image alignment: {change.alignment_label}{score}")
    lines += [f"Warning: {warning}" for warning in change.warnings]
    return lines


def _summary_text(request: ReportRequest, place_name: str | None) -> str:
    """A short plain-language summary written by fixed rules from the report's own facts."""
    where = f"{request.location.lat:.4f}, {request.location.lon:.4f}"
    if place_name:
        where += f" (near {place_name})"
    sentences = [
        f"This report covers the monitoring point at {where}, shown on the {LAYER_NAMES[request.layer]} map layer."
    ]

    change = request.change_detection
    if change is None:
        sentences.append("No image comparison (change detection) was run for this report.")
    else:
        dates = ""
        if change.before_date and change.after_date:
            dates = f" dated {change.before_date} and {change.after_date}"
            if change.days_between is not None:
                dates += f" ({change.days_between} days apart)"
        sentences.append(
            f"Two images{dates} were compared at {change.sensitivity} sensitivity: "
            f"{change.changed_percent:.2f}% of the compared image differs, which is rated \"{change.change_level_label.lower()}\"."
        )
        if change.alignment_label and change.alignment_label.lower() in ("poor", "fair"):
            sentences.append(
                f"The two images lined up {change.alignment_label.lower()}ly, so this result should be treated with extra caution."
            )
        if change.warnings:
            count = len(change.warnings)
            sentences.append(
                f"The comparison raised {count} warning{'s' if count != 1 else ''}, listed below."
            )
        sentences.append(
            "The percentage shows how much of the picture differs, not what changed or why."
        )

    sentences.append(
        "Flood assessment and satellite analysis have not been run, so this report makes no statement about flood risk or land cover."
    )
    return " ".join(sentences)


def _next_steps(request: ReportRequest) -> list[str]:
    steps: list[str] = []
    change = request.change_detection
    if change is None:
        steps.append(
            "Upload two images of the same area on the Change Detection page and compare them."
        )
    else:
        if change.alignment_label and change.alignment_label.lower() in ("poor", "fair"):
            steps.append(
                "Use two images of the same place with the same zoom and orientation, then compare again."
            )
        if change.warnings:
            steps.append("Read the comparison warnings before relying on the result.")
        level = change.change_level_label.lower()
        if "significant" in level or "major" in level:
            steps.append(
                "Look at the highlighted areas on the overlay yourself and check them against other sources before drawing conclusions."
            )
    steps.append(
        "Run the flood assessment and satellite analysis once the GeoGuard models are connected."
    )
    return steps


def _render_text(title: str, generated: str, sections: list[ReportSection]) -> str:
    blocks = [f"{section.title.upper()}\n{section.body}" for section in sections]
    return (
        "GEOGUARD | EARTH INTELLIGENCE\n"
        f"{title}\n"
        f"Generated: {generated}\n\n"
        + "\n\n".join(blocks)
        + "\n\nEND OF REPORT"
    )


async def build_report(request: ReportRequest) -> ReportResponse:
    warnings: list[str] = []
    generated_dt = datetime.now(timezone.utc)
    generated = generated_dt.strftime("%Y-%m-%d %H:%M UTC")

    place_name = None
    if request.include_map:
        try:
            place_name = await geocoding.reverse_place(
                request.location.lat, request.location.lon
            )
        except ApiError:
            warnings.append("The nearest place name could not be looked up.")

    sections: list[ReportSection] = []

    if request.include_summary:
        sections.append(
            ReportSection(
                id="summary",
                title="Summary",
                body=_summary_text(request, place_name)
                + "\n\nThis summary is put together automatically from the information in this report using fixed rules.",
            )
        )

    if request.include_map:
        sections.append(
            ReportSection(
                id="map",
                title="Map information",
                body="\n".join(
                    [
                        f"Latitude: {request.location.lat:.6f}",
                        f"Longitude: {request.location.lon:.6f}",
                        f"Nearest place: {place_name or 'Not available'}",
                        f"Selected map layer: {LAYER_NAMES[request.layer]}",
                    ]
                ),
            )
        )

    if request.include_workflow:
        change = request.change_detection
        sections.append(
            ReportSection(
                id="workflow",
                title="Workflow status",
                body="\n".join(
                    [
                        "Flood assessment: Not processed",
                        "Satellite analysis: Not processed",
                        "Change detection: "
                        + ("Completed (details below)" if change else "Not processed"),
                    ]
                ),
            )
        )
        if change:
            sections.append(
                ReportSection(
                    id="change_detection",
                    title="Change detection results",
                    body="\n".join(_change_lines(change)),
                )
            )

    if request.include_summary:
        sections.append(
            ReportSection(
                id="next_steps",
                title="Suggested next steps",
                body="\n".join(f"- {step}" for step in _next_steps(request)),
            )
        )

    if request.include_limitations:
        sections.append(
            ReportSection(
                id="limitations",
                title="Data and model limitations",
                body="\n".join(f"- {item}" for item in LIMITATIONS),
            )
        )

    if not sections:
        raise ApiError("Choose at least one section to include in the report.", 422)

    return ReportResponse(
        title=request.title,
        generated_at=generated_dt.isoformat(timespec="seconds"),
        place_name=place_name,
        sections=sections,
        warnings=warnings,
        text=_render_text(request.title, generated, sections),
    )
