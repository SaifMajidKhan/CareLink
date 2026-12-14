
import pytest

from app.core.social_config import (
    SocialProviderUnavailableError,
    get_public_api_url,
    get_google_browser_config,
)


CLIENT_ID = "test-client.apps.googleusercontent.com"
CLIENT_SECRET = "synthetic-test-secret"
API_URL = "https://api.example.com"


@pytest.fixture(autouse=True)
def clean_configuration(monkeypatch):
    for name in (
        "PUBLIC_API_URL",
        "RENDER_EXTERNAL_URL",
        "GOOGLE_CLIENT_IDS",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def configured_google(monkeypatch):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS", CLIENT_ID
    )

    monkeypatch.setenv(
        "GOOGLE_CLIENT_ID", CLIENT_ID
    )

    monkeypatch.setenv(
        "GOOGLE_CLIENT_SECRET", CLIENT_SECRET
    )

    monkeypatch.setenv(
        "PUBLIC_API_URL", API_URL
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://api.example.com",
        "https://api.example.com/",
    ],
)
def test_valid_public_url(monkeypatch, url):
    monkeypatch.setenv("PUBLIC_API_URL", url)

    assert get_public_api_url() == API_URL


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://api.example.com",
        "https://",
        "https://api.example.com/path",
        "https://api.example.com?query=1",
        "https://api.example.com#fragment",
        "https://user@api.example.com",
        "https://user:pass@api.example.com",
        "https://api.example.com:8000",
        "https://api.example.com:invalid",
        "https://api.example.com\\evil",
        "https://api .example.com",
        "https://api.example.com?",
        "https://api.example.com#",
    ],
)
def test_invalid_public_url(monkeypatch, url):
    monkeypatch.setenv("PUBLIC_API_URL", url)

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_public_api_url()


def test_render_url_fallback(monkeypatch):
    monkeypatch.setenv(
        "RENDER_EXTERNAL_URL", API_URL
    )

    assert get_public_api_url() == API_URL


def test_explicit_url_takes_precedence(monkeypatch):
    monkeypatch.setenv(
        "PUBLIC_API_URL", API_URL
    )

    monkeypatch.setenv(
        "RENDER_EXTERNAL_URL",
        "https://other.example.com",
    )

    assert get_public_api_url() == API_URL


def test_google_browser_configuration(
    configured_google,
):
    config = get_google_browser_config()

    assert config.client_id == CLIENT_ID
    assert config.client_secret == CLIENT_SECRET

    assert config.redirect_uri == (
        API_URL + "/auth/social/google/callback"
    )


def test_google_secret_hidden_from_repr(
    configured_google,
):
    config = get_google_browser_config()

    assert CLIENT_SECRET not in repr(config)


@pytest.mark.parametrize(
    "name",
    [
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_CLIENT_IDS",
        "PUBLIC_API_URL",
    ],
)
def test_missing_google_configuration(
    monkeypatch,
    configured_google,
    name,
):
    monkeypatch.delenv(name)

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_google_browser_config()


def test_untrusted_browser_client(
    monkeypatch,
    configured_google,
):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_ID",
        "untrusted.apps.googleusercontent.com",
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_google_browser_config()
