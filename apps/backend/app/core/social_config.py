
import os

from dataclasses import dataclass, field
from urllib.parse import urlsplit

from dotenv import load_dotenv


load_dotenv()


class SocialProviderUnavailableError(Exception):
    """Social authentication provider is unavailable."""


def get_google_client_ids() -> tuple[str, ...]:
    """Return the explicitly configured Google audiences."""

    raw_value = os.getenv("GOOGLE_CLIENT_IDS", "")

    client_ids = tuple(
        dict.fromkeys(
            value.strip()
            for value in raw_value.split(",")
            if value.strip()
        )
    )

    if not client_ids:
        raise SocialProviderUnavailableError(
            "Google authentication is not configured"
        )

    if any(
        not client_id.endswith(
            ".apps.googleusercontent.com"
        )
        or any(
            character.isspace()
            for character in client_id
        )
        for client_id in client_ids
    ):
        raise SocialProviderUnavailableError(
            "Google authentication configuration is invalid"
        )

    return client_ids


@dataclass(frozen=True)
class GoogleBrowserConfig:
    client_id: str

    client_secret: str = field(repr=False)

    redirect_uri: str


def get_public_api_url() -> str:
    """Return the trusted public HTTPS API origin."""

    raw_url = (
        os.getenv("PUBLIC_API_URL", "").strip()
        or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    )

    try:
        parsed = urlsplit(raw_url)

        if (
            not raw_url
            or any(c.isspace() for c in raw_url)
            or "\\" in raw_url
            or parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or "?" in raw_url
            or "#" in raw_url
            or parsed.port not in (None, 443)
        ):
            raise ValueError

    except ValueError:
        raise SocialProviderUnavailableError(
            "Public API URL is not configured correctly"
        ) from None

    return f"https://{parsed.netloc}".rstrip("/")


def get_google_browser_config() -> GoogleBrowserConfig:
    """Load trusted server-side Google OAuth settings."""

    client_id = os.getenv(
        "GOOGLE_CLIENT_ID", ""
    ).strip()

    client_secret = os.getenv(
        "GOOGLE_CLIENT_SECRET", ""
    ).strip()

    if (
        not client_id
        or not client_secret
        or client_id not in get_google_client_ids()
    ):
        raise SocialProviderUnavailableError(
            "Google browser authentication is not configured"
        )

    public_api_url = get_public_api_url()

    return GoogleBrowserConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=(
            f"{public_api_url}"
            "/auth/social/google/callback"
        ),
    )

@dataclass(frozen=True)
class GoogleNativeConfig:
    client_id: str
    authorized_parties: tuple[str, ...]


def get_google_native_config() -> GoogleNativeConfig:
    """Load trusted native Google authentication settings."""

    client_id = os.getenv(
        "GOOGLE_CLIENT_ID", ""
    ).strip()

    raw_parties = os.getenv(
        "GOOGLE_NATIVE_CLIENT_IDS", ""
    )

    authorized_parties = tuple(
        dict.fromkeys(
            value.strip()
            for value in raw_parties.split(",")
            if value.strip()
        )
    )

    if (
        not client_id
        or not authorized_parties
        or client_id not in get_google_client_ids()
    ):
        raise SocialProviderUnavailableError(
            "Google native authentication is not configured"
        )

    if any(
        not party.endswith(
            ".apps.googleusercontent.com"
        )
        or any(
            character.isspace()
            for character in party
        )
        or party == client_id
        for party in authorized_parties
    ):
        raise SocialProviderUnavailableError(
            "Google native authentication configuration is invalid"
        )

    return GoogleNativeConfig(
        client_id=client_id,
        authorized_parties=authorized_parties,
    )