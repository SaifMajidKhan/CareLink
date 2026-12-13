import re
import secrets
from hashlib import sha256


REFRESH_TOKEN_BYTES = 32
REFRESH_TOKEN_LENGTH = 43

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


def generate_refresh_token() -> str:
    """Generate a cryptographically secure opaque token."""

    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def is_valid_refresh_token(token: str) -> bool:
    """Validate the expected refresh token format."""

    return (
        isinstance(token, str)
        and len(token) == REFRESH_TOKEN_LENGTH
        and _TOKEN_PATTERN.fullmatch(token) is not None
    )


def hash_refresh_token(token: str) -> str:
    """Return the SHA-256 digest of a valid refresh token."""

    if not is_valid_refresh_token(token):
        raise ValueError("Invalid refresh token")

    return sha256(token.encode("ascii")).hexdigest()