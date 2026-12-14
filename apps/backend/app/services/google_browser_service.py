
from urllib.parse import urlencode

import httpx

from app.core.social_config import (
    GoogleBrowserConfig,
    SocialProviderUnavailableError,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
    VerifiedSocialIdentity,
)

from app.core.social_tokens import (
    create_pkce_challenge,
)

from app.services.google_auth_service import (
    verify_google_identity,
)

from app.services.social_flow_service import (
    StartedSocialFlow,
    ClaimedSocialFlow,
)


GOOGLE_AUTHORIZATION_URL = (
    "https://accounts.google.com/o/oauth2/v2/auth"
)

GOOGLE_TOKEN_URL = (
    "https://oauth2.googleapis.com/token"
)


def build_google_authorization_url(
    config: GoogleBrowserConfig,
    flow: StartedSocialFlow,
) -> str:
    """Build a Google OAuth authorization request."""

    if flow.provider != "google":
        raise InvalidSocialIdentityError(
            "Invalid Google authentication flow"
        )

    parameters = {
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": flow.state,
        "nonce": flow.nonce,
        "prompt": "select_account",
        "code_challenge": create_pkce_challenge(
            flow.provider_verifier
        ),
        "code_challenge_method": "S256",
    }

    return (
        f"{GOOGLE_AUTHORIZATION_URL}"
        f"?{urlencode(parameters)}"
    )


def exchange_google_authorization_code(
    config: GoogleBrowserConfig,
    flow: ClaimedSocialFlow,
    code: str,
) -> VerifiedSocialIdentity:
    """Exchange Google's code and verify the returned identity."""

    if (
        flow.provider != "google"
        or not isinstance(code, str)
        or not code
        or len(code) > 4096
        or any(c.isspace() for c in code)
    ):
        raise InvalidSocialIdentityError(
            "Invalid Google authorization code"
        )

    payload = {
        "client_id": config.client_id,
        "client_secret": config.client_secret,
        "redirect_uri": config.redirect_uri,
        "code": code,
        "grant_type": "authorization_code",
        "code_verifier": flow.provider_verifier,
    }

    try:
        with httpx.Client(
            timeout=httpx.Timeout(10.0),
            follow_redirects=False,
        ) as client:
            response = client.post(
                GOOGLE_TOKEN_URL,
                data=payload,
                headers={
                    "Accept": "application/json",
                },
            )

    except httpx.RequestError:
        raise SocialProviderUnavailableError(
            "Google authentication is temporarily unavailable"
        ) from None

    if response.status_code == 400:
        raise InvalidSocialIdentityError(
            "Invalid Google authorization code"
        )

    if response.status_code != 200:
        raise SocialProviderUnavailableError(
            "Google authentication is temporarily unavailable"
        )

    try:
        data = response.json()

    except ValueError:
        raise SocialProviderUnavailableError(
            "Invalid Google authentication response"
        ) from None

    if not isinstance(data, dict):
        raise SocialProviderUnavailableError(
            "Invalid Google authentication response"
        )

    raw_token = data.get("id_token")

    if not isinstance(raw_token, str) or not raw_token:
        raise InvalidSocialIdentityError(
            "Invalid Google identity"
        )

    return verify_google_identity(
        raw_token,
        expected_nonce=flow.nonce,
        expected_client_id=config.client_id,
    )
