
from urllib.parse import urlencode

import httpx

from app.core.social_config import (
    FacebookBrowserConfig,
    SocialProviderUnavailableError,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
    VerifiedSocialIdentity,
)

from app.services.facebook_auth_service import (
    verify_facebook_identity,
)

from app.services.social_flow_service import (
    StartedSocialFlow,
    ClaimedSocialFlow,
)


def build_facebook_authorization_url(
    config: FacebookBrowserConfig,
    flow: StartedSocialFlow,
) -> str:
    """Build a Facebook OAuth authorization request."""

    if flow.provider != "facebook":
        raise InvalidSocialIdentityError(
            "Invalid Facebook authentication flow"
        )

    parameters = {
        "client_id": config.provider.app_id,
        "redirect_uri": config.redirect_uri,
        "response_type": "code",
        "scope": "email,public_profile",
        "state": flow.state,
    }

    return (
        "https://www.facebook.com/"
        f"{config.provider.graph_version}/dialog/oauth"
        f"?{urlencode(parameters)}"
    )


def exchange_facebook_authorization_code(
    config: FacebookBrowserConfig,
    flow: ClaimedSocialFlow,
    code: str,
) -> VerifiedSocialIdentity:
    """Exchange a Facebook code and verify its identity."""

    if (
        flow.provider != "facebook"
        or not isinstance(code, str)
        or not code
        or len(code) > 4096
        or any(
            ord(character) < 33
            or ord(character) > 126
            for character in code
        )
    ):
        raise InvalidSocialIdentityError(
            "Invalid Facebook authorization code"
        )

    parameters = {
        "client_id": config.provider.app_id,
        "client_secret": config.provider.app_secret,
        "redirect_uri": config.redirect_uri,
        "code": code,
    }

    try:
        with httpx.Client(
            timeout=httpx.Timeout(10.0),
            follow_redirects=False,
        ) as client:
            response = client.get(
                (
                    f"{config.provider.graph_base_url}"
                    "/oauth/access_token"
                ),
                params=parameters,
                headers={
                    "Accept": "application/json",
                },
            )

    except httpx.RequestError:
        raise SocialProviderUnavailableError(
            "Facebook authentication is temporarily unavailable"
        ) from None

    if response.status_code in (400, 401, 403):
        raise InvalidSocialIdentityError(
            "Invalid Facebook authorization code"
        )

    if response.status_code != 200:
        raise SocialProviderUnavailableError(
            "Facebook authentication is temporarily unavailable"
        )

    try:
        payload = response.json()

    except ValueError:
        raise SocialProviderUnavailableError(
            "Invalid Facebook authentication response"
        ) from None

    if not isinstance(payload, dict):
        raise SocialProviderUnavailableError(
            "Invalid Facebook authentication response"
        )

    if "error" in payload:
        raise InvalidSocialIdentityError(
            "Invalid Facebook authorization code"
        )

    access_token = payload.get("access_token")

    if not isinstance(access_token, str) or not access_token:
        raise InvalidSocialIdentityError(
            "Invalid Facebook identity"
        )

    return verify_facebook_identity(access_token)
