
import os
from datetime import datetime, timedelta, timezone
from uuid import UUID
from dataclasses import dataclass

import jwt
from dotenv import load_dotenv

load_dotenv()


JWT_ALGORITHM = "HS256"
MINIMUM_SECRET_BYTES = 32

@dataclass(frozen=True)
class AccessTokenClaims:
    user_id: UUID
    session_id: UUID

def get_jwt_secret() -> str:
    """Validate and return the configured JWT signing secret."""

    secret_key = os.getenv("JWT_SECRET_KEY")

    if not secret_key or not secret_key.strip():
        raise RuntimeError(
            "JWT_SECRET_KEY is not configured"
        )

    if len(secret_key.encode("utf-8")) < MINIMUM_SECRET_BYTES:
        raise RuntimeError(
            "JWT_SECRET_KEY must contain at least 32 bytes"
        )

    algorithm = os.getenv(
        "JWT_ALGORITHM",
        JWT_ALGORITHM,
    )

    if algorithm != JWT_ALGORITHM:
        raise RuntimeError(
            "Unsupported JWT algorithm"
        )

    return secret_key


def get_token_expiration_minutes() -> int:
    """Validate the configured access token lifetime."""

    try:
        expire_minutes = int(
            os.getenv(
                "ACCESS_TOKEN_EXPIRE_MINUTES",
                "30",
            )
        )
    except ValueError:
        raise RuntimeError(
            "Token expiration must be an integer"
        ) from None

    if expire_minutes <= 0:
        raise RuntimeError(
            "Token expiration must be positive"
        )

    return expire_minutes


def create_access_token(
    user_id: UUID,
    session_id: UUID,
    session_expires_at: datetime | None = None,
) -> str:
    """Create a signed, session-bound JWT access token."""

    secret_key = get_jwt_secret()
    expire_minutes = get_token_expiration_minutes()

    now = datetime.now(timezone.utc)

    expires_at = now + timedelta(
        minutes=expire_minutes
    )

    if session_expires_at is not None:
        if (
            session_expires_at.tzinfo is None
            or session_expires_at.utcoffset() is None
        ):
            raise ValueError(
                "Session expiration must be timezone-aware"
            )

        expires_at = min(
            expires_at,
            session_expires_at,
        )

    if int(expires_at.timestamp()) <= int(now.timestamp()):
        raise ValueError(
            "Insufficient remaining session lifetime"
        )

    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "iat": now,
        "exp": expires_at,
        "type": "access",
    }

    return jwt.encode(
        payload,
        secret_key,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(
    token: str,
) -> AccessTokenClaims:
    """Verify a JWT and return its user and session identifiers."""

    secret_key = get_jwt_secret()

    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[JWT_ALGORITHM],
            options={
                "require": [
                    "sub",
                    "sid",
                    "iat",
                    "exp",
                    "type",
                ],
            },
        )

        if payload["type"] != "access":
            raise jwt.InvalidTokenError(
                "Invalid token type"
            )

        if type(payload["iat"]) is not int:
            raise jwt.InvalidTokenError(
                "Invalid issued-at claim"
            )

        if type(payload["exp"]) is not int:
            raise jwt.InvalidTokenError(
                "Invalid expiration claim"
            )

        if payload["exp"] <= payload["iat"]:
            raise jwt.InvalidTokenError(
                "Invalid token lifetime"
            )

        if not isinstance(payload["sid"], str):
            raise jwt.InvalidTokenError(
                "Invalid session identifier"
            )

        return AccessTokenClaims(
            user_id=UUID(payload["sub"]),
            session_id=UUID(payload["sid"]),
        )

    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        AttributeError,
    ):
        raise ValueError(
            "Invalid or expired access token"
        ) from None
