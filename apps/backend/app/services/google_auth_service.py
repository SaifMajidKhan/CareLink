
from google.auth.exceptions import (
    GoogleAuthError,
    TransportError,
)
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from pydantic import (
    EmailStr,
    TypeAdapter,
    ValidationError,
)

from app.core.social_config import (
    SocialProviderUnavailableError,
    get_google_client_ids,
    get_google_native_config,
)
from app.core.social_identity import (
    InvalidSocialIdentityError,
    VerifiedSocialIdentity,
)


MAX_GOOGLE_TOKEN_LENGTH = 16384

GOOGLE_ISSUERS = frozenset({
    "accounts.google.com",
    "https://accounts.google.com",
})

email_validator = TypeAdapter(EmailStr)


class GoogleVerificationRequest(Request):
    """Bound the timeout of Google verification requests."""

    def __call__(
        self,
        url,
        method="GET",
        body=None,
        headers=None,
        timeout=10,
        **kwargs,
    ):
        return super().__call__(
            url=url,
            method=method,
            body=body,
            headers=headers,
            timeout=min(timeout, 10),
            **kwargs,
        )


def _verify_google_claims(
    raw_token: str,
) -> dict:
    """Cryptographically verify a Google ID token."""

    if (
        not isinstance(raw_token, str)
        or not raw_token
        or len(raw_token) > MAX_GOOGLE_TOKEN_LENGTH
        or raw_token.count(".") != 2
        or any(
            character.isspace()
            for character in raw_token
        )
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    try:
        claims = id_token.verify_oauth2_token(
            raw_token,
            GoogleVerificationRequest(),
            audience=None,
        )

    except TransportError:
        raise SocialProviderUnavailableError(
            "Google authentication is temporarily unavailable"
        ) from None

    except (
        GoogleAuthError,
        ValueError,
        TypeError,
        KeyError,
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        ) from None

    if not isinstance(claims, dict):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    issuer = claims.get("iss")

    if (
        not isinstance(issuer, str)
        or issuer not in GOOGLE_ISSUERS
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    return claims


def _extract_google_identity(
    claims: dict,
) -> VerifiedSocialIdentity:
    """Extract normalized identity from verified claims."""

    subject = claims.get("sub")

    if (
        not isinstance(subject, str)
        or not subject
        or len(subject) > 255
        or subject != subject.strip()
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    if claims.get("email_verified") is not True:
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    raw_email = claims.get("email")

    if not isinstance(raw_email, str):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    try:
        email = str(
            email_validator.validate_python(
                raw_email
            )
        ).strip().lower()

    except ValidationError:
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        ) from None

    if len(email) > 255:
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    name = claims.get("name")

    if not isinstance(name, str):
        name = ""

    name = name.strip()

    if len(name) < 2:
        name = "Google User"

    name = name[:150]

    return VerifiedSocialIdentity(
        provider="google",
        subject=subject,
        email=email,
        full_name=name,
    )


def verify_google_identity(
    raw_token: str,
    *,
    expected_nonce: str,
    expected_client_id: str | None = None,
) -> VerifiedSocialIdentity:
    """Verify a browser-based Google identity."""

    client_ids = get_google_client_ids()

    if expected_client_id is not None:
        if expected_client_id not in client_ids:
            raise SocialProviderUnavailableError(
                "Google authentication configuration is invalid"
            )

        client_ids = (expected_client_id,)

    if (
        not isinstance(expected_nonce, str)
        or not expected_nonce
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    claims = _verify_google_claims(raw_token)

    audience = claims.get("aud")
    authorized_party = claims.get("azp")

    if (
        not isinstance(audience, str)
        or audience not in client_ids
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    if authorized_party is not None:
        if (
            not isinstance(authorized_party, str)
            or authorized_party not in client_ids
        ):
            raise InvalidSocialIdentityError(
                "Invalid Google identity"
            )

    if claims.get("nonce") != expected_nonce:
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    return _extract_google_identity(claims)


def verify_native_google_identity(
    raw_token: str,
) -> VerifiedSocialIdentity:
    """Verify a native Google SDK identity."""

    config = get_google_native_config()

    claims = _verify_google_claims(raw_token)

    audience = claims.get("aud")
    authorized_party = claims.get("azp")

    if (
        not isinstance(audience, str)
        or audience != config.client_id
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    if (
        not isinstance(authorized_party, str)
        or authorized_party
        not in config.authorized_parties
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    return _extract_google_identity(claims)
