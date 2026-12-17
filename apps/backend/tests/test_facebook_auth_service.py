import hashlib
import hmac
import time

import httpx
import pytest

from app.core.social_config import (
    SocialProviderUnavailableError,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
)

from app.services import facebook_auth_service

from tests.test_facebook_config import (
    APP_ID,
    APP_SECRET,
    GRAPH_VERSION,
    clean_configuration,
    configured_facebook,
)


TOKEN = "synthetic-facebook-user-access-token"

SUBJECT = "123456789"

BASE_URL = (
    f"https://graph.facebook.com/{GRAPH_VERSION}"
)


@pytest.fixture
def debug_data():
    now = int(time.time())

    return {
        "is_valid": True,
        "app_id": APP_ID,
        "type": "USER",
        "user_id": SUBJECT,
        "expires_at": now + 3600,
        "data_access_expires_at": now + 7200,
    }


@pytest.fixture
def profile():
    return {
        "id": SUBJECT,
        "name": "Facebook Test Patient",
        "email": "Patient@example.com",
    }


@pytest.fixture
def graph_mock(
    monkeypatch,
    configured_facebook,
    debug_data,
    profile,
):
    calls = []

    def handler(request):
        calls.append(request)

        if request.url.path.endswith(
            "/debug_token"
        ):
            return httpx.Response(
                200,
                json={"data": debug_data},
            )

        if request.url.path.endswith("/me"):
            return httpx.Response(
                200,
                json=profile,
            )

        pytest.fail(
            "Unexpected Facebook endpoint"
        )

    original_client = httpx.Client

    def mock_client(*args, **kwargs):
        kwargs["transport"] = (
            httpx.MockTransport(handler)
        )

        return original_client(
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        facebook_auth_service.httpx,
        "Client",
        mock_client,
    )

    return calls


def verify(token=TOKEN):
    return (
        facebook_auth_service
        .verify_facebook_identity(token)
    )


def test_valid_facebook_identity(graph_mock):
    identity = verify()

    assert identity.provider == "facebook"

    assert identity.subject == SUBJECT

    assert identity.email == (
        "patient@example.com"
    )

    assert identity.full_name == (
        "Facebook Test Patient"
    )

    assert len(graph_mock) == 2


def test_graph_request_security(graph_mock):
    verify()

    debug_request, profile_request = graph_mock

    assert str(
        debug_request.url.copy_with(query=None)
    ) == f"{BASE_URL}/debug_token"

    assert debug_request.method == "GET"

    assert debug_request.url.params[
        "input_token"
    ] == TOKEN

    assert debug_request.headers[
        "Authorization"
    ] == f"Bearer {APP_ID}|{APP_SECRET}"

    assert str(
        profile_request.url.copy_with(query=None)
    ) == f"{BASE_URL}/me"

    assert profile_request.headers[
        "Authorization"
    ] == f"Bearer {TOKEN}"

    assert profile_request.url.params[
        "fields"
    ] == "id,name,email"

    expected_proof = hmac.new(
        APP_SECRET.encode(),
        TOKEN.encode(),
        hashlib.sha256,
    ).hexdigest()

    assert profile_request.url.params[
        "appsecret_proof"
    ] == expected_proof

    assert APP_SECRET not in str(
        debug_request.url
    )

    assert APP_SECRET not in str(
        profile_request.url
    )

    assert TOKEN not in str(
        profile_request.url
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("is_valid", False),
        ("is_valid", "true"),
        ("app_id", "untrusted-app"),
        ("type", "APP"),
        ("type", "PAGE"),
        ("user_id", ""),
        ("user_id", None),
        ("user_id", 123),
        ("user_id", " subject "),
        ("user_id", "x" * 256),
        ("expires_at", 0),
        ("expires_at", True),
        ("expires_at", "9999999999"),
        ("data_access_expires_at", 0),
        ("data_access_expires_at", True),
        (
            "data_access_expires_at",
            "9999999999",
        ),
    ],
)
def test_invalid_debug_claims(
    graph_mock,
    debug_data,
    field,
    value,
):
    debug_data[field] = value

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()

    assert len(graph_mock) == 1


@pytest.mark.parametrize(
    "field",
    [
        "is_valid",
        "app_id",
        "type",
        "user_id",
        "expires_at",
        "data_access_expires_at",
    ],
)
def test_missing_debug_claims(
    graph_mock,
    debug_data,
    field,
):
    debug_data.pop(field)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()

    assert len(graph_mock) == 1


@pytest.mark.parametrize(
    "field",
    [
        "expires_at",
        "data_access_expires_at",
    ],
)
def test_expired_token(
    graph_mock,
    debug_data,
    field,
):
    debug_data[field] = (
        int(time.time()) - 60
    )

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()

    assert len(graph_mock) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "different-user"),
        ("id", None),
        ("email", None),
        ("email", ""),
        ("email", "invalid-email"),
        ("email", 123),
    ],
)
def test_invalid_profile(
    graph_mock,
    profile,
    field,
    value,
):
    profile[field] = value

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()

    assert len(graph_mock) == 2


@pytest.mark.parametrize(
    "field",
    ["id", "email"],
)
def test_missing_profile_field(
    graph_mock,
    profile,
    field,
):
    profile.pop(field)

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()


@pytest.mark.parametrize(
    "name",
    [None, "", " ", "A", 123],
)
def test_fallback_name(
    graph_mock,
    profile,
    name,
):
    profile["name"] = name

    assert verify().full_name == (
        "Facebook User"
    )


def test_long_name_truncated(
    graph_mock,
    profile,
):
    profile["name"] = "x" * 200

    assert len(
        verify().full_name
    ) == 150


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "short",
        "x" * 16385,
        "x" * 30 + " ",
        "x" * 30 + "\n",
        "x" * 30 + "\x00",
        "x" * 30 + "é",
    ],
)
def test_invalid_token_rejected_locally(
    graph_mock,
    token,
):
    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify(token)

    assert graph_mock == []


def test_unconfigured_provider(
    graph_mock,
    monkeypatch,
):
    monkeypatch.delenv(
        "FACEBOOK_APP_SECRET"
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        verify()

    assert graph_mock == []


@pytest.fixture
def custom_transport(
    monkeypatch,
    configured_facebook,
):
    def install(handler):
        original_client = httpx.Client

        def mock_client(*args, **kwargs):
            kwargs["transport"] = (
                httpx.MockTransport(handler)
            )

            return original_client(
                *args,
                **kwargs,
            )

        monkeypatch.setattr(
            facebook_auth_service.httpx,
            "Client",
            mock_client,
        )

    return install


@pytest.mark.parametrize(
    "status",
    [400, 401, 403],
)
def test_provider_rejects_token(
    custom_transport,
    status,
):
    custom_transport(
        lambda request: httpx.Response(
            status,
            json={
                "error": "sensitive-provider-error",
            },
        )
    )

    with pytest.raises(
        InvalidSocialIdentityError
    ) as exc:
        verify()

    assert "sensitive" not in str(
        exc.value
    )


@pytest.mark.parametrize(
    "status",
    [301, 302, 429, 500, 503],
)
def test_provider_unavailable(
    custom_transport,
    status,
):
    calls = []

    def handler(request):
        calls.append(request)

        return httpx.Response(
            status,
            headers={
                "Location": (
                    "https://untrusted.example.com"
                ),
            },
        )

    custom_transport(handler)

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        verify()

    assert len(calls) == 1


def test_provider_timeout(custom_transport):
    def handler(request):
        raise httpx.ReadTimeout(
            "sensitive-network-details",
            request=request,
        )

    custom_transport(handler)

    with pytest.raises(
        SocialProviderUnavailableError
    ) as exc:
        verify()

    assert "sensitive" not in str(
        exc.value
    )


def test_malformed_provider_json(
    custom_transport,
):
    custom_transport(
        lambda request: httpx.Response(
            200,
            content=b"not-json",
        )
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        verify()


@pytest.mark.parametrize(
    "payload",
    [[], None, "invalid"],
)
def test_invalid_provider_response(
    custom_transport,
    payload,
):
    custom_transport(
        lambda request: httpx.Response(
            200,
            json=payload,
        )
    )

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        verify()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"data": None},
        {"data": []},
        {"error": {"message": "invalid"}},
    ],
)
def test_invalid_debug_response(
    custom_transport,
    payload,
):
    custom_transport(
        lambda request: httpx.Response(
            200,
            json=payload,
        )
    )

    with pytest.raises(
        InvalidSocialIdentityError
    ):
        verify()


def test_profile_provider_failure(
    custom_transport,
    debug_data,
):
    calls = []

    def handler(request):
        calls.append(request)

        if request.url.path.endswith(
            "/debug_token"
        ):
            return httpx.Response(
                200,
                json={"data": debug_data},
            )

        return httpx.Response(503)

    custom_transport(handler)

    with pytest.raises(
        SocialProviderUnavailableError
    ):
        verify()

    assert len(calls) == 2