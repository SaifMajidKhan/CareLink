
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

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
    generate_social_token,
)

from app.services import google_browser_service
from app.services import google_auth_service

from app.services.social_flow_service import (
    StartedSocialFlow,
    ClaimedSocialFlow,
)


@pytest.fixture
def config():
    return GoogleBrowserConfig(
        client_id="browser.apps.googleusercontent.com",
        client_secret="synthetic-secret",
        redirect_uri=(
            "https://api.example.com"
            "/auth/social/google/callback"
        ),
    )


@pytest.fixture
def started():
    return StartedSocialFlow(
        provider="google",
        state=generate_social_token(),
        nonce=generate_social_token(),
        provider_verifier=generate_social_token(),
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(minutes=10)
        ),
    )


@pytest.fixture
def claimed(started):
    return ClaimedSocialFlow(
        provider=started.provider,
        state=started.state,
        nonce=started.nonce,
        provider_verifier=started.provider_verifier,
    )


def mock_transport(monkeypatch, handler):
    original_client = httpx.Client

    def create_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(
            handler
        )

        return original_client(*args, **kwargs)

    monkeypatch.setattr(
        google_browser_service.httpx,
        "Client",
        create_client,
    )


def test_authorization_url(config, started):
    url = (
        google_browser_service
        .build_google_authorization_url(
            config,
            started,
        )
    )

    parsed = urlsplit(url)
    query = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.hostname == "accounts.google.com"
    assert parsed.path == "/o/oauth2/v2/auth"

    assert query["client_id"] == [config.client_id]
    assert query["redirect_uri"] == [config.redirect_uri]
    assert query["response_type"] == ["code"]
    assert query["scope"] == ["openid email profile"]
    assert query["state"] == [started.state]
    assert query["nonce"] == [started.nonce]
    assert query["prompt"] == ["select_account"]

    assert query["code_challenge_method"] == ["S256"]

    assert query["code_challenge"] == [
        create_pkce_challenge(
            started.provider_verifier
        )
    ]

    assert "client_secret" not in query
    assert "code_verifier" not in query
    assert config.client_secret not in url


def test_authorization_rejects_wrong_provider(
    config,
    started,
):
    with pytest.raises(InvalidSocialIdentityError):
        google_browser_service.build_google_authorization_url(
            config,
            replace(started, provider="facebook"),
        )


def test_successful_code_exchange(
    monkeypatch,
    config,
    claimed,
):
    expected_identity = VerifiedSocialIdentity(
        provider="google",
        subject="test-subject",
        email="patient@example.com",
        full_name="Test Patient",
    )

    def handler(request):
        assert request.method == "POST"

        assert str(request.url) == (
            "https://oauth2.googleapis.com/token"
        )

        body = parse_qs(
            request.content.decode("utf-8")
        )

        assert body["client_id"] == [config.client_id]

        assert body["client_secret"] == [
            config.client_secret
        ]

        assert body["redirect_uri"] == [
            config.redirect_uri
        ]

        assert body["grant_type"] == [
            "authorization_code"
        ]

        assert body["code"] == ["provider-code"]

        assert body["code_verifier"] == [
            claimed.provider_verifier
        ]

        return httpx.Response(
            200,
            json={"id_token": "synthetic-id-token"},
        )

    def verify(
        raw_token,
        *,
        expected_nonce,
        expected_client_id,
    ):
        assert raw_token == "synthetic-id-token"

        assert expected_nonce == claimed.nonce

        assert expected_client_id == config.client_id

        return expected_identity

    mock_transport(monkeypatch, handler)

    monkeypatch.setattr(
        google_browser_service,
        "verify_google_identity",
        verify,
    )

    result = (
        google_browser_service
        .exchange_google_authorization_code(
            config,
            claimed,
            "provider-code",
        )
    )

    assert result == expected_identity


@pytest.mark.parametrize(
    "code",
    [
        None,
        "",
        "a" * 4097,
        "invalid code",
        "code\n",
    ],
)
def test_invalid_authorization_code(
    config,
    claimed,
    code,
):
    with pytest.raises(InvalidSocialIdentityError):
        google_browser_service.exchange_google_authorization_code(
            config,
            claimed,
            code,
        )


@pytest.mark.parametrize(
    "status",
    [301, 302, 401, 403, 429, 500, 503],
)
def test_provider_unavailable(
    monkeypatch,
    config,
    claimed,
    status,
):
    mock_transport(
        monkeypatch,
        lambda request: httpx.Response(
            status,
            headers={
                "Location": "https://other.example.com"
            },
        ),
    )

    with pytest.raises(SocialProviderUnavailableError):
        google_browser_service.exchange_google_authorization_code(
            config,
            claimed,
            "provider-code",
        )


def test_provider_rejects_code(
    monkeypatch,
    config,
    claimed,
):
    mock_transport(
        monkeypatch,
        lambda request: httpx.Response(
            400,
            json={"error": "invalid_grant"},
        ),
    )

    with pytest.raises(InvalidSocialIdentityError):
        google_browser_service.exchange_google_authorization_code(
            config,
            claimed,
            "provider-code",
        )


def test_provider_timeout(
    monkeypatch,
    config,
    claimed,
):
    def handler(request):
        raise httpx.ReadTimeout(
            "Synthetic timeout",
            request=request,
        )

    mock_transport(monkeypatch, handler)

    with pytest.raises(SocialProviderUnavailableError):
        google_browser_service.exchange_google_authorization_code(
            config,
            claimed,
            "provider-code",
        )


@pytest.mark.parametrize(
    "data",
    [{}, {"id_token": None}, {"id_token": ""}],
)
def test_missing_id_token(
    monkeypatch,
    config,
    claimed,
    data,
):
    mock_transport(
        monkeypatch,
        lambda request: httpx.Response(
            200,
            json=data,
        ),
    )

    with pytest.raises(InvalidSocialIdentityError):
        google_browser_service.exchange_google_authorization_code(
            config,
            claimed,
            "provider-code",
        )


def test_malformed_provider_response(
    monkeypatch,
    config,
    claimed,
):
    mock_transport(
        monkeypatch,
        lambda request: httpx.Response(
            200,
            text="not-json",
        ),
    )

    with pytest.raises(SocialProviderUnavailableError):
        google_browser_service.exchange_google_authorization_code(
            config,
            claimed,
            "provider-code",
        )


@pytest.mark.parametrize(
    "audience, authorized_party, accepted",
    [
        ("browser", None, True),
        ("browser", "browser", True),
        ("native", None, False),
        ("browser", "native", False),
        ("native", "browser", False),
    ],
)
def test_browser_specific_audience(
    monkeypatch,
    config,
    claimed,
    audience,
    authorized_party,
    accepted,
):
    native_id = "native.apps.googleusercontent.com"

    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS",
        f"{config.client_id},{native_id}",
    )

    ids = {
        "browser": config.client_id,
        "native": native_id,
    }

    claims = {
        "iss": "https://accounts.google.com",
        "aud": ids[audience],
        "nonce": claimed.nonce,
        "sub": "synthetic-subject",
        "email_verified": True,
        "email": "patient@example.com",
        "name": "Test Patient",
    }

    if authorized_party is not None:
        claims["azp"] = ids[authorized_party]

    monkeypatch.setattr(
        google_auth_service.id_token,
        "verify_oauth2_token",
        lambda *args, **kwargs: claims,
    )

    if accepted:
        result = google_auth_service.verify_google_identity(
            "header.payload.signature",
            expected_nonce=claimed.nonce,
            expected_client_id=config.client_id,
        )

        assert result.email == "patient@example.com"

    else:
        with pytest.raises(InvalidSocialIdentityError):
            google_auth_service.verify_google_identity(
                "header.payload.signature",
                expected_nonce=claimed.nonce,
                expected_client_id=config.client_id,
            )
