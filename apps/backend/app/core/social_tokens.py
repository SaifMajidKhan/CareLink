
import base64
import hashlib
import hmac
import re
import secrets


SOCIAL_FLOW_LIFETIME_SECONDS = 600
SOCIAL_HANDOFF_LIFETIME_SECONDS = 90

_TOKEN_PATTERN = re.compile(
    r"[A-Za-z0-9_-]{43}"
)

_VERIFIER_PATTERN = re.compile(
    r"[A-Za-z0-9._~-]{43,128}"
)


def generate_social_token() -> str:
    """Generate a cryptographically secure flow credential."""
    return secrets.token_urlsafe(32)


def is_valid_social_token(value: str) -> bool:
    return (
        isinstance(value, str)
        and _TOKEN_PATTERN.fullmatch(value) is not None
    )


def hash_social_token(value: str) -> str:
    """Store only the SHA-256 digest of a flow credential."""
    if not is_valid_social_token(value):
        raise ValueError("Invalid social flow credential")

    return hashlib.sha256(
        value.encode("ascii")
    ).hexdigest()


def create_pkce_challenge(verifier: str) -> str:
    """Create an RFC 7636 S256 challenge."""
    if (
        not isinstance(verifier, str)
        or _VERIFIER_PATTERN.fullmatch(verifier) is None
    ):
        raise ValueError("Invalid PKCE verifier")

    digest = hashlib.sha256(
        verifier.encode("ascii")
    ).digest()

    return base64.urlsafe_b64encode(
        digest
    ).decode("ascii").rstrip("=")


def verify_pkce_challenge(
    verifier: str,
    expected_challenge: str,
) -> bool:
    if not is_valid_social_token(expected_challenge):
        return False

    try:
        actual_challenge = create_pkce_challenge(
            verifier
        )
    except ValueError:
        return False

    return hmac.compare_digest(
        actual_challenge,
        expected_challenge,
    )


def verify_social_token(
    value: str,
    expected_digest: str,
) -> bool:
    if (
        not isinstance(expected_digest, str)
        or re.fullmatch(
            r"[0-9a-f]{64}",
            expected_digest,
        ) is None
    ):
        return False

    try:
        actual_digest = hash_social_token(value)
    except ValueError:
        return False

    return hmac.compare_digest(
        actual_digest,
        expected_digest,
    )
