from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import UserRole


class AccountDeletionSummary(BaseModel):
    role: UserRole

    connections: int = Field(ge=0)
    medicines: int = Field(ge=0)
    reports: int = Field(ge=0)
    readings: int = Field(ge=0)
    notes_written: int = Field(ge=0)


class AccountDeletionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal["DELETE"]


class AccountDeletionResponse(BaseModel):
    deleted: Literal[True] = True