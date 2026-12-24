import os
from enum import Enum


class RateLimitOperation(str, Enum):
    LOGIN = "login"
    REGISTER = "register"
    REFRESH = "refresh"
    SOCIAL_START = "social_start"
    SOCIAL_CALLBACK = "social_callback"
    SOCIAL_EXCHANGE = "social_exchange"
    SOCIAL_NATIVE = "social_native"
    PROVIDERS = "providers"
    CONNECTION_REQUEST = "connection_request"


DEFAULT_LIMITS = {
    RateLimitOperation.LOGIN: 10,
    RateLimitOperation.REGISTER: 5,
    RateLimitOperation.REFRESH: 30,
    RateLimitOperation.SOCIAL_START: 10,
    RateLimitOperation.SOCIAL_CALLBACK: 30,
    RateLimitOperation.SOCIAL_EXCHANGE: 10,
    RateLimitOperation.SOCIAL_NATIVE: 10,
    RateLimitOperation.PROVIDERS: 60,
    RateLimitOperation.CONNECTION_REQUEST: 10,
}


RATE_LIMIT_WINDOW_SECONDS = 60


def read_rate_limit(
    variable: str,
    default: int,
) -> int:
    raw_value = os.getenv(
        variable,
        str(default),
    )

    try:
        limit = int(raw_value)

    except ValueError:
        raise RuntimeError(
            f"Invalid rate limit configuration: {variable}"
        ) from None

    if not 1 <= limit <= 10000:
        raise RuntimeError(
            f"Rate limit out of range: {variable}"
        )

    return limit


def get_rate_limit(
    operation: RateLimitOperation,
) -> int:
    operation = RateLimitOperation(operation)

    return read_rate_limit(
        f"AUTH_RATE_LIMIT_{operation.value.upper()}",
        DEFAULT_LIMITS[operation],
    )


def get_login_account_rate_limit() -> int:
    return read_rate_limit(
        "AUTH_RATE_LIMIT_LOGIN_ACCOUNT",
        20,
    )


def get_rate_limit_secret() -> bytes:
    secret = os.getenv("JWT_SECRET_KEY")

    if not secret or not secret.strip():
        raise RuntimeError(
            "Missing rate limit secret configuration"
        )

    return secret.encode("utf-8")