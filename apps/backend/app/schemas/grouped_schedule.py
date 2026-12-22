from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    model_validator,
)

from app.core.schedule_time import ScheduleTimezone


DailyTime = Annotated[
    str,
    Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$"),
]


class GroupedScheduleCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str = Field(min_length=1, max_length=100)
    instructions: str = Field(
        min_length=1,
        max_length=300,
    )
    times: list[DailyTime] = Field(
        min_length=1,
        max_length=8,
    )
    start: date
    end: date | None = None
    timezone: ScheduleTimezone = "Asia/Karachi"
    important: StrictBool = False

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.end is not None and self.end < self.start:
            raise ValueError("End date cannot precede start date")

        if len(set(self.times)) != len(self.times):
            raise ValueError("Duplicate schedule times")

        self.times = sorted(self.times)

        return self


class GroupedScheduleRead(BaseModel):
    id: UUID
    version: int
    received_at: datetime
    name: str
    instructions: str
    times: list[str]
    start: date
    end: date | None
    timezone: ScheduleTimezone
    important: bool


class StopGroupedSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    end: date


class GroupedScheduleImportance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    important: StrictBool


class GroupedScheduleDeleteResponse(BaseModel):
    deleted: UUID