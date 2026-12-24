from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    computed_field,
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

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(
        cls,
        value: datetime,
    ) -> datetime:
        if value.tzinfo is None:
            return value.replace(
                tzinfo=timezone.utc
            )

        return value.astimezone(timezone.utc)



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

class UnifiedRegistrationRequest(BaseModel):
    """Registration contract for mobile and web clients."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: SecretStr = Field(
        min_length=8,
        max_length=128,
    )
    role: Literal["patient", "caregiver"]

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value

    def to_user_create(self) -> UserCreate:
        """Convert client data into the internal schema."""

        return UserCreate(
            full_name=self.name,
            email=self.email,
            password=self.password.get_secret_value(),
        )

class UnifiedLoginRequest(BaseModel):
    """JSON credentials accepted from connected clients."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr

class UnifiedUserRead(UserRead):
    """Safe user profile compatible with connected clients."""

    condition: Literal[
        "",
        "hypertension",
        "diabetes",
        "both",
    ] = ""

    @computed_field
    @property
    def name(self) -> str:
        return self.full_name

    @computed_field
    @property
    def enabled(self) -> bool:
        return self.is_active

class UnifiedTokenResponse(TokenResponse):
    """Authentication response shared by connected clients."""

    user: UnifiedUserRead

    @computed_field
    @property
    def token(self) -> str:
        """Compatibility alias for the access token."""

        return self.access_token

class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LogoutResponse(BaseModel):
    signed_out: bool