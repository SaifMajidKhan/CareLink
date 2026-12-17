
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.core.social_config import (
    FacebookConfig,
    FacebookBrowserConfig,
    SocialProviderUnavailableError,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
    VerifiedSocialIdentity,
)

from app.core.social_tokens import generate_social_token

from app.services.social_flow_service import (
    StartedSocialFlow,
    ClaimedSocialFlow,
)

from app.services import facebook_browser_service as service


APP_ID = "123456789"
APP_SECRET = "synthetic-facebook-secret"
GRAPH_VERSION = "v99.0"

REDIRECT_URI = (
    "https://api.example.com"
    "/auth/social/facebook/callback"
)

CODE = "synthetic-facebook-authorization-code"
TOKEN = "synthetic-facebook-access-token"


@pytest.fixture
def config():
    return FacebookBrowserConfig(
        provider=FacebookConfig(
            app_id=APP_ID,
            app_secret=APP_SECRET,
            graph_version=GRAPH_VERSION,
        ),
        redirect_uri=REDIRECT_URI,
    )


@pytest.fixture
def started_flow():
    return StartedSocialFlow(
        provider="facebook",
        state=generate_social_token(),
        nonce=generate_social_token(),
        provider_verifier=generate_social_token(),
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(minutes=10)
        ),
    )


@pytest.fixture
def claimed_flow(started_flow):
    return ClaimedSocialFlow(
        provider=started_flow.provider,
        state=started_flow.state,
        nonce=started_flow.nonce,
        provider_verifier=started_flow.provider_verifier,
    )


@pytest.fixture
def identity():
    return VerifiedSocialIdentity(
        provider="facebook",
        subject="123456789",
        email="patient@example.com",
        full_name="Facebook Test Patient",
    )


@pytest.fixture
def transport(monkeypatch):
    def install(handler):
        original_client = httpx.Client

        def mock_client(*args, **kwargs):
            assert kwargs["follow_redirects"] is False

            kwargs["transport"] = (
                httpx.MockTransport(handler)
            )

            return original_client(*args, **kwargs)

        monkeypatch.setattr(
            service.httpx,
            "Client",
            mock_client,
        )

    return install


def test_authorization_url(config, started_flow):
    url = service.build_facebook_authorization_url(
        config,
        started_flow,
    )

    parsed = urlsplit(url)
    parameters = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc == "www.facebook.com"
    assert parsed.path == "/v99.0/dialog/oauth"

    assert parameters == {
        "client_id": [APP_ID],
        "redirect_uri": [REDIRECT_URI],
        "response_type": ["code"],
        "scope": ["email,public_profile"],
        "state": [started_flow.state],
    }

    assert APP_SECRET not in url
    assert started_flow.nonce not in url
    assert started_flow.provider_verifier not in url


def test_authorization_rejects_google_flow(
    config,
    started_flow,
):
    from dataclasses import replace

    flow = replace(
        started_flow,
        provider="google",
    )

    with pytest.raises(InvalidSocialIdentityError):
        service.build_facebook_authorization_url(
            config,
            flow,
        )


def test_successful_code_exchange(
    config,
    claimed_flow,
    identity,
    transport,
    monkeypatch,
):
    calls = []
    verified_tokens = []

    def handler(request):
        calls.append(request)

        assert request.method == "GET"
        assert request.url.scheme == "https"
        assert request.url.host == "graph.facebook.com"
        assert request.url.path == (
            "/v99.0/oauth/access_token"
        )

        assert dict(request.url.params) == {
            "client_id": APP_ID,
            "client_secret": APP_SECRET,
            "redirect_uri": REDIRECT_URI,
            "code": CODE,
        }

        return httpx.Response(
            200,
            json={
                "access_token": TOKEN,
                "token_type": "bearer",
            },
        )

    def verify(token):
        verified_tokens.append(token)
        return identity

    transport(handler)

    monkeypatch.setattr(
        service,
        "verify_facebook_identity",
        verify,
    )

    result = service.exchange_facebook_authorization_code(
        config,
        claimed_flow,
        CODE,
    )

    assert result == identity
    assert len(calls) == 1
    assert verified_tokens == [TOKEN]


@pytest.mark.parametrize(
    "code",
    [
        None,
        "",
        123,
        "x" * 4097,
        "code with spaces",
        "code\n",
        "code\x00",
        "codeé",
    ],
)
def test_invalid_code(
    config,
    claimed_flow,
    transport,
    code,
):
    def handler(request):
        pytest.fail("Unexpected provider request")

    transport(handler)

    with pytest.raises(InvalidSocialIdentityError):
        service.exchange_facebook_authorization_code(
            config,
            claimed_flow,
            code,
        )


def test_exchange_rejects_google_flow(
    config,
    claimed_flow,
    transport,
):
    from dataclasses import replace

    flow = replace(
        claimed_flow,
        provider="google",
    )

    def handler(request):
        pytest.fail("Unexpected provider request")

    transport(handler)

    with pytest.raises(InvalidSocialIdentityError):
        service.exchange_facebook_authorization_code(
            config,
            flow,
            CODE,
        )


@pytest.mark.parametrize("status", [400, 401, 403])
def test_provider_rejects_code(
    config,
    claimed_flow,
    transport,
    status,
):
    transport(
        lambda request: httpx.Response(
            status,
            json={
                "error": {
                    "message": APP_SECRET,
                },
            },
        )
    )

    with pytest.raises(
        InvalidSocialIdentityError
    ) as exc:
        service.exchange_facebook_authorization_code(
            config,
            claimed_flow,
            CODE,
        )

    assert APP_SECRET not in str(exc.value)
    assert CODE not in str(exc.value)


@pytest.mark.parametrize(
    "status",
    [301, 302, 307, 429, 500, 503],
)
def test_provider_unavailable(
    config,
    claimed_flow,
    transport,
    status,
):
    calls = []

    def handler(request):
        calls.append(request)

        return httpx.Response(
            status,
            headers={
                "Location": "https://untrusted.example.com",
            },
        )

    transport(handler)

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        service.exchange_facebook_authorization_code(
            config,
            claimed_flow,
            CODE,
        )

    assert len(calls) == 1


def test_provider_timeout(
    config,
    claimed_flow,
    transport,
):
    def handler(request):
        raise httpx.ReadTimeout(
            APP_SECRET,
            request=request,
        )

    transport(handler)

    with pytest.raises(
        SocialProviderUnavailableError
    ) as exc:
        service.exchange_facebook_authorization_code(
            config,
            claimed_flow,
            CODE,
        )

    assert APP_SECRET not in str(exc.value)


def test_malformed_json(
    config,
    claimed_flow,
    transport,
):
    transport(
        lambda request: httpx.Response(
            200,
            content=b"invalid-json",
        )
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        service.exchange_facebook_authorization_code(
            config,
            claimed_flow,
            CODE,
        )


@pytest.mark.parametrize(
    "payload",
    [[], "invalid", 123],
)
def test_invalid_response_type(
    config,
    claimed_flow,
    transport,
    payload,
):
    transport(
        lambda request: httpx.Response(
            200,
            json=payload,
        )
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        service.exchange_facebook_authorization_code(
            config,
            claimed_flow,
            CODE,
        )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"access_token": ""},
        {"access_token": None},
        {"access_token": 123},
        {"error": {"message": "invalid-code"}},
    ],
)
def test_invalid_token_response(
    config,
    claimed_flow,
    transport,
    payload,
    monkeypatch,
):
    transport(
        lambda request: httpx.Response(
            200,
            json=payload,
        )
    )

    def verify(token):
        pytest.fail("Unexpected identity verification")

    monkeypatch.setattr(
        service,
        "verify_facebook_identity",
        verify,
    )

    with pytest.raises(InvalidSocialIdentityError):
        service.exchange_facebook_authorization_code(
            config,
            claimed_flow,
            CODE,
        )


@pytest.mark.parametrize(
    "exception_type",
    [
        InvalidSocialIdentityError,
        SocialProviderUnavailableError,
    ],
)
def test_identity_verification_failure(
    config,
    claimed_flow,
    transport,
    monkeypatch,
    exception_type,
):
    transport(
        lambda request: httpx.Response(
            200,
            json={"access_token": TOKEN},
        )
    )

    def verify(token):
        raise exception_type("Verification failed")

    monkeypatch.setattr(
        service,
        "verify_facebook_identity",
        verify,
    )

    with pytest.raises(exception_type):
        service.exchange_facebook_authorization_code(
            config,
            claimed_flow,
            CODE,
        )
