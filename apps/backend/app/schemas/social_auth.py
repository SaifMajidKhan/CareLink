
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
)


class SocialProviderStatus(BaseModel):
    available: bool
    native_available: bool


class SocialProvidersResponse(BaseModel):
    google: SocialProviderStatus
    facebook: SocialProviderStatus


class SocialStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code_challenge: str = Field(
        min_length=43,
        max_length=43,
        pattern=r"^[A-Za-z0-9_-]{43}$",
    )


class SocialStartResponse(BaseModel):
    authorization_url: str
    state: str


class SocialExchangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: str = Field(
        min_length=43,
        max_length=43,
        pattern=r"^[A-Za-z0-9_-]{43}$",
        repr=False,
    )

    code: SecretStr = Field(
        min_length=43,
        max_length=43,
    )

    code_verifier: SecretStr = Field(
        min_length=43,
        max_length=128,
    )

class GoogleNativeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id_token: SecretStr = Field(
        min_length=40,
        max_length=16384,
        repr=False,
    )

class FacebookNativeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: SecretStr = Field(
        min_length=20,
        max_length=16384,
        repr=False,
    )