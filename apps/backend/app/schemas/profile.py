from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


HealthCondition = Literal[
    "",
    "hypertension",
    "diabetes",
    "both",
]


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=2,
        max_length=150,
    )

    condition: HealthCondition = ""

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        if isinstance(value, str):
            return " ".join(value.split())

        return value


class CaregiverProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clinic_name: str = Field(
        max_length=120,
    )

    @field_validator("clinic_name", mode="before")
    @classmethod
    def normalize_clinic_name(cls, value):
        if isinstance(value, str):
            return " ".join(value.split())

        return value


class CaregiverProfileRead(BaseModel):
    clinic_name: str


class SharedPatientProfileRead(BaseModel):
    id: UUID
    name: str
    role: Literal["patient"] = "patient"
    condition: HealthCondition