import hashlib
import hmac
import time
import httpx


from pydantic import (
    EmailStr,
    TypeAdapter,
    ValidationError,
)

from app.core.social_config import (
    FacebookConfig,
    SocialProviderUnavailableError,
    get_facebook_config,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
    VerifiedSocialIdentity,
)


MAX_FACEBOOK_TOKEN_LENGTH = 16384

email_validator = TypeAdapter(EmailStr)


def _invalid_identity():
    return InvalidSocialIdentityError(
        "Invalid Facebook identity"
    )


def _provider_unavailable():
    return SocialProviderUnavailableError(
        "Facebook authentication is temporarily unavailable"
    )


def _validate_access_token(
    access_token: str,
) -> None:
    if (
        not isinstance(access_token, str)
        or len(access_token) < 20
        or len(access_token)
        > MAX_FACEBOOK_TOKEN_LENGTH
        or any(
            ord(character) < 33
            or ord(character) > 126
            for character in access_token
        )
    ):
        raise _invalid_identity()


def create_appsecret_proof(
    access_token: str,
    app_secret: str,
) -> str:
    """Generate Facebook's HMAC-SHA256 proof."""

    return hmac.new(
        app_secret.encode("utf-8"),
        access_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _graph_get(
    client: httpx.Client,
    config: FacebookConfig,
    endpoint: str,
    *,
    params: dict,
    bearer_token: str,
) -> dict:
    """Perform a controlled Facebook Graph request."""

    try:
        response = client.get(
            f"{config.graph_base_url}/{endpoint}",
            params=params,
            headers={
                "Authorization": (
                    f"Bearer {bearer_token}"
                ),
                "Accept": "application/json",
            },
        )

    except httpx.RequestError:
        raise _provider_unavailable() from None

    if response.status_code in (
        400,
        401,
        403,
    ):
        raise _invalid_identity()

    if response.status_code != 200:
        raise _provider_unavailable()

    try:
        payload = response.json()

    except ValueError:
        raise _provider_unavailable() from None

    if not isinstance(payload, dict):
        raise _provider_unavailable()

    if "error" in payload:
        raise _invalid_identity()

    return payload


def _verify_debug_token(
    client: httpx.Client,
    config: FacebookConfig,
    access_token: str,
) -> str:
    """Validate the Facebook token and return its user ID."""

    app_access_token = (
        f"{config.app_id}|{config.app_secret}"
    )

    payload = _graph_get(
        client,
        config,
        "debug_token",
        params={
            "input_token": access_token,
        },
        bearer_token=app_access_token,
    )

    data = payload.get("data")

    if not isinstance(data, dict):
        raise _invalid_identity()

    if data.get("is_valid") is not True:
        raise _invalid_identity()

    if data.get("app_id") != config.app_id:
        raise _invalid_identity()

    if data.get("type") != "USER":
        raise _invalid_identity()

    subject = data.get("user_id")

    if (
        not isinstance(subject, str)
        or not subject
        or len(subject) > 255
        or subject != subject.strip()
    ):
        raise _invalid_identity()

    now = int(time.time())

    for field in (
        "expires_at",
        "data_access_expires_at",
    ):
        expiration = data.get(field)

        if (
            type(expiration) is not int
            or expiration <= now
        ):
            raise _invalid_identity()

    return subject


def _fetch_facebook_identity(
    client: httpx.Client,
    config: FacebookConfig,
    access_token: str,
    expected_subject: str,
) -> VerifiedSocialIdentity:
    """Retrieve and normalize a validated Facebook profile."""

    profile = _graph_get(
        client,
        config,
        "me",
        params={
            "fields": "id,name,email",
            "appsecret_proof": (
                create_appsecret_proof(
                    access_token,
                    config.app_secret,
                )
            ),
        },
        bearer_token=access_token,
    )

    if profile.get("id") != expected_subject:
        raise _invalid_identity()

    raw_email = profile.get("email")

    if not isinstance(raw_email, str):
        raise _invalid_identity()

    try:
        email = str(
            email_validator.validate_python(
                raw_email
            )
        ).strip().lower()

    except ValidationError:
        raise _invalid_identity() from None

    if len(email) > 255:
        raise _invalid_identity()

    name = profile.get("name")

    if not isinstance(name, str):
        name = ""

    name = name.strip()

    if len(name) < 2:
        name = "Facebook User"

    name = name[:150]

    return VerifiedSocialIdentity(
        provider="facebook",
        subject=expected_subject,
        email=email,
        full_name=name,
    )


def verify_facebook_identity(
    access_token: str,
) -> VerifiedSocialIdentity:
    """Verify a classic Facebook user access token."""

    config = get_facebook_config()

    _validate_access_token(access_token)

    with httpx.Client(
        timeout=httpx.Timeout(10.0),
        follow_redirects=False,
    ) as client:
        subject = _verify_debug_token(
            client,
            config,
            access_token,
        )

        return _fetch_facebook_identity(
            client,
            config,
            access_token,
            subject,
        )