import pytest

from app.core.social_config import (
    SocialProviderUnavailableError,
    get_facebook_config,
    get_facebook_browser_config,
)


APP_ID = "123456789012345"

APP_SECRET = "synthetic-facebook-secret"

GRAPH_VERSION = "v99.0"


@pytest.fixture(autouse=True)
def clean_configuration(monkeypatch):
    for name in (
        "FACEBOOK_APP_ID",
        "FACEBOOK_APP_SECRET",
        "FACEBOOK_GRAPH_VERSION",
        "PUBLIC_API_URL",
        "RENDER_EXTERNAL_URL",
    ):
        monkeypatch.delenv(
            name,
            raising=False,
        )


@pytest.fixture
def configured_facebook(monkeypatch):
    monkeypatch.setenv(
        "FACEBOOK_APP_ID",
        APP_ID,
    )

    monkeypatch.setenv(
        "FACEBOOK_APP_SECRET",
        APP_SECRET,
    )

    monkeypatch.setenv(
        "FACEBOOK_GRAPH_VERSION",
        GRAPH_VERSION,
    )


def test_valid_configuration(
    configured_facebook,
):
    config = get_facebook_config()

    assert config.app_id == APP_ID

    assert config.app_secret == APP_SECRET

    assert config.graph_version == GRAPH_VERSION

    assert config.graph_base_url == (
        "https://graph.facebook.com/v99.0"
    )


def test_secret_hidden_from_repr(
    configured_facebook,
):
    config = get_facebook_config()

    assert APP_SECRET not in repr(config)


@pytest.mark.parametrize(
    "name",
    [
        "FACEBOOK_APP_ID",
        "FACEBOOK_APP_SECRET",
        "FACEBOOK_GRAPH_VERSION",
    ],
)
def test_missing_configuration(
    configured_facebook,
    monkeypatch,
    name,
):
    monkeypatch.delenv(name)

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_facebook_config()


@pytest.mark.parametrize(
    "value",
    [
        "",
        "invalid-app",
        "123 456",
        "123/456",
        "1" * 33,
    ],
)
def test_invalid_app_id(
    configured_facebook,
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "FACEBOOK_APP_ID",
        value,
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_facebook_config()


@pytest.mark.parametrize(
    "value",
    [
        "",
        "secret with spaces",
        "secret|value",
        "x" * 513,
    ],
)
def test_invalid_app_secret(
    configured_facebook,
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "FACEBOOK_APP_SECRET",
        value,
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_facebook_config()


@pytest.mark.parametrize(
    "value",
    [
        "",
        "99.0",
        "latest",
        "v99",
        "v99.0/path",
        "https://example.com",
        "v99.0?test=1",
        "v99.0#fragment",
    ],
)
def test_invalid_graph_version(
    configured_facebook,
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "FACEBOOK_GRAPH_VERSION",
        value,
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_facebook_config()


def test_native_without_public_url(
    configured_facebook,
):
    assert get_facebook_config().app_id == APP_ID


def test_browser_requires_public_url(
    configured_facebook,
):
    with pytest.raises(
        SocialProviderUnavailableError
    ):
        get_facebook_browser_config()


def test_browser_configuration(
    configured_facebook,
    monkeypatch,
):
    monkeypatch.setenv(
        "PUBLIC_API_URL",
        "https://api.example.com",
    )

    config = get_facebook_browser_config()

    assert config.redirect_uri == (
        "https://api.example.com"
        "/auth/social/facebook/callback"
    )

    assert APP_SECRET not in repr(config)


def test_render_url_fallback(
    configured_facebook,
    monkeypatch,
):
    monkeypatch.setenv(
        "RENDER_EXTERNAL_URL",
        "https://carelink.example.com",
    )

    config = get_facebook_browser_config()

    assert config.redirect_uri == (
        "https://carelink.example.com"
        "/auth/social/facebook/callback"
    )