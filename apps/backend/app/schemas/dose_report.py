from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    model_validator,
)


class DoseReportCreate(BaseModel):
    """Client-compatible medication dose report."""

    model_config = ConfigDict(
        extra="forbid",
    )

    request_id: str = Field(
        min_length=8,
        max_length=80,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )

    schedule_id: UUID

    day: date

    time: str = Field(
        pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$",
    )

    outcome: Literal["taken", "skipped"]

    taken_at: AwareDatetime | None = None

    recorded_at: AwareDatetime

    approximate: StrictBool = False

    expected_version: int = Field(
        default=0,
        ge=0,
        strict=True,
    )

    reason: str = Field(
        default="",
        max_length=300,
    )

    @model_validator(mode="after")
    def validate_report(self):
        latest_allowed = (
            datetime.now(timezone.utc)
            + timedelta(minutes=2)
        )

        if self.recorded_at > latest_allowed:
            raise ValueError(
                "Recording time cannot be in the future"
            )

        if (
            self.taken_at is not None
            and self.taken_at > latest_allowed
        ):
            raise ValueError(
                "Taken time cannot be in the future"
            )

        if self.outcome == "taken":
            if self.taken_at is None:
                raise ValueError(
                    "Taken time is required"
                )

            if self.taken_at > self.recorded_at:
                raise ValueError(
                    "Taken time cannot follow recording time"
                )

        if self.outcome == "skipped":
            if (
                self.taken_at is not None
                or self.approximate
            ):
                raise ValueError(
                    "Skipped doses cannot have a taken time"
                )

        self.reason = self.reason.strip()

        if self.expected_version > 0 and not self.reason:
            raise ValueError(
                "A correction requires an explanation"
            )

        self.recorded_at = self.recorded_at.astimezone(
            timezone.utc
        )

        if self.taken_at is not None:
            self.taken_at = self.taken_at.astimezone(
                timezone.utc
            )

        return self

class DoseReportRead(BaseModel):
    id: UUID
    version: int
    request_id: str | None
    schedule_id: UUID
    day: date
    time: str
    outcome: Literal["taken", "skipped", "missed"]
    taken_at: AwareDatetime | None
    recorded_at: AwareDatetime
    received_at: AwareDatetime
    approximate: bool
    expected_version: int
    reason: str


class ScheduledDoseRead(BaseModel):
    key: str
    schedule_id: UUID
    day: date
    time: str
    name: str
    instructions: str
    timezone: str
    important: bool
    scheduled_at: AwareDatetime
    report: DoseReportRead | None
    status: Literal[
        "taken",
        "skipped",
        "missed",
        "not_confirmed",
        "upcoming",
    ]


class ReportingSummary(BaseModel):
    taken: int
    skipped: int
    missed: int
    not_confirmed: int
    expected: int
    reporting_coverage: float | None
    received_at: AwareDatetime
    ml: dict
    definition: str