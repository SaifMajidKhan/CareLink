from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    field_validator,
)


ConnectionState = Literal[
    "pending",
    "active",
    "declined",
    "removed",
]


class ConnectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: UUID

    @field_validator("patient_id", mode="before")
    @classmethod
    def normalize_patient_id(cls, value):
        if isinstance(value, str):
            return value.strip().removeprefix(
                "carelink:patient:"
            )

        return value


class ConnectionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal[
        "accept",
        "decline",
        "remove",
        "leave",
    ]


class ConnectionRequestRead(BaseModel):
    id: UUID
    state: ConnectionState


class ConnectionDecisionRead(BaseModel):
    state: ConnectionState


class ConnectionRead(BaseModel):
    id: UUID
    patient: UUID
    caregiver: UUID
    state: ConnectionState

    patient_name: str
    caregiver_name: str
    caregiver_role: Literal["caregiver"]

    caregiver_clinic_name: str | None = None

    initiated_by: Literal["patient", "caregiver"]