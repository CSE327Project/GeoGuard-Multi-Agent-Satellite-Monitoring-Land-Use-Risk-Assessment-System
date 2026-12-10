import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LatLon(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class ChangeSummary(BaseModel):
    """The numbers from a finished change-detection run (POST /api/change-detection).

    The frontend passes back what it received, so the report only ever states
    results that were really computed."""

    model_config = ConfigDict(extra="forbid")

    changed_percent: float = Field(ge=0, le=100)
    change_level_label: str = Field(min_length=1, max_length=60)
    sensitivity: Literal["low", "medium", "high"]
    before_date: date | None = None
    after_date: date | None = None
    days_between: int | None = Field(default=None, ge=0, le=40000)
    alignment_label: str | None = Field(default=None, max_length=60)
    alignment_score: float | None = Field(default=None, ge=-1, le=1)
    changed_pixels: int | None = Field(default=None, ge=0)
    total_pixels: int | None = Field(default=None, ge=0)
    warnings: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("warnings")
    @classmethod
    def _short_warnings(cls, value: list[str]) -> list[str]:
        return [_one_line(item)[:300] for item in value]


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="GeoGuard Monitoring Report", max_length=120)
    location: LatLon
    layer: Literal["satellite", "street", "terrain"] = "satellite"
    include_map: bool = True
    include_workflow: bool = True
    include_limitations: bool = True
    change_detection: ChangeSummary | None = None
    include_summary: bool = True

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        value = _one_line(value)
        if not value:
            raise ValueError("The report title cannot be empty.")
        return value


class ReportSection(BaseModel):
    id: str
    title: str
    body: str


class ReportResponse(BaseModel):
    title: str
    generated_at: str
    place_name: str | None
    sections: list[ReportSection]
    warnings: list[str]
    # The whole report as plain text - what the "Download text report" button saves.
    text: str
