from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)

from app.models import UserRole



class UserCreate(BaseModel):
    """Data accepted when registering a new user."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_full_name(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value


class UserRead(BaseModel):
    """Safe user information returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: datetime


class UserLogin(BaseModel):
    """Data accepted when logging in."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Authentication tokens returned after successful login."""

    access_token: str
    token_type: str = "bearer"
    refresh_token: str
    session_id: UUID
    session_expires_at: datetime

class RefreshTokenRequest(BaseModel):
    """Credentials accepted when renewing authentication."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: SecretStr = Field(
        min_length=43,
        max_length=43,
    )