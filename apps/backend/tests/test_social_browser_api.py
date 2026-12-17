
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from sqlalchemy import func, select

from app.api import social_auth

from app.core.social_identity import (
    VerifiedSocialIdentity,
)

from app.core.social_tokens import (
    create_pkce_challenge,
    generate_social_token,
    hash_social_token,
)

from app.models import (
    User,
    SocialFlow,
    SocialIdentity,
    AuthSession,
)

from tests.test_registration import client


CLIENT_ID = "browser.apps.googleusercontent.com"


@pytest.fixture(autouse=True)
def clean_configuration(monkeypatch):
    for name in (
        "PUBLIC_API_URL",
        "RENDER_EXTERNAL_URL",
        "GOOGLE_CLIENT_IDS",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_NATIVE_CLIENT_IDS",
        "FACEBOOK_APP_ID",
        "FACEBOOK_APP_SECRET",
        "FACEBOOK_GRAPH_VERSION",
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
        "GOOGLE_CLIENT_SECRET",
        "synthetic-secret",
    )

    monkeypatch.setenv(
        "PUBLIC_API_URL",
        "https://api.example.com",
    )


@pytest.fixture
def identity():
    return VerifiedSocialIdentity(
        provider="google",
        subject=f"subject-{uuid4().hex}",
        email=f"patient-{uuid4().hex}@example.com",
        full_name="Browser Test Patient",
    )


def begin(api):
    verifier = generate_social_token()

    response = api.post(
        "/auth/social/google/start",
        json={
            "code_challenge": (
                create_pkce_challenge(verifier)
            ),
        },
    )

    assert response.status_code == 200

    return response.json(), verifier


def mock_google(monkeypatch, identity):
    monkeypatch.setattr(
        social_auth,
        "exchange_google_authorization_code",
        lambda *args, **kwargs: identity,
    )


def callback(api, state):
    return api.get(
        "/auth/social/google/callback",
        params={
            "state": state,
            "code": "synthetic-provider-code",
        },
        follow_redirects=False,
    )


def exchange(api, state, code, verifier):
    return api.post(
        "/auth/social/exchange",
        json={
            "state": state,
            "code": code,
            "code_verifier": verifier,
        },
    )


def redirect_parameters(response):
    assert response.status_code == 303

    location = urlsplit(
        response.headers["location"]
    )

    assert location.scheme == "carelink"
    assert location.netloc == "auth"
    assert location.path == "/callback"

    assert response.headers["cache-control"] == (
        "no-store"
    )

    assert response.headers["referrer-policy"] == (
        "no-referrer"
    )

    return parse_qs(location.query)


def test_unconfigured_providers(client):
    api, _ = client

    response = api.get("/auth/providers")

    assert response.status_code == 200

    assert response.json() == {
        "google": {
            "available": False,
            "native_available": False,
        },
        "facebook": {
            "available": False,
            "native_available": False,
        },
    }


def test_configured_google_provider(
    client,
    configured_google,
):
    api, _ = client

    response = api.get("/auth/providers")

    assert response.status_code == 200

    assert response.json()["google"] == {
        "available": True,
        "native_available": False,
    }


@pytest.mark.parametrize(
    "provider, expected_status",
    [
        ("google", 503),
        ("facebook", 503),
        ("unknown", 404),
    ],
)
def test_unavailable_start(
    client,
    provider,
    expected_status,
):
    api, _ = client

    response = api.post(
        f"/auth/social/{provider}/start",
        json={
            "code_challenge": (
                create_pkce_challenge(
                    generate_social_token()
                )
            ),
        },
    )

    assert response.status_code == expected_status


def test_start_creates_pending_flow(
    client,
    configured_google,
):
    api, session_factory = client

    started, verifier = begin(api)

    url = urlsplit(
        started["authorization_url"]
    )

    assert url.hostname == "accounts.google.com"

    query = parse_qs(url.query)

    assert query["state"] == [started["state"]]

    with session_factory() as db:
        flow = db.get(
            SocialFlow,
            hash_social_token(started["state"]),
        )

        assert flow.status == "pending"

        assert flow.code_challenge == (
            create_pkce_challenge(verifier)
        )


def test_complete_browser_authentication(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    api, session_factory = client

    mock_google(monkeypatch, identity)

    started, verifier = begin(api)

    response = callback(
        api,
        started["state"],
    )

    parameters = redirect_parameters(response)

    assert parameters["state"] == [
        started["state"]
    ]

    assert set(parameters) == {"state", "code"}

    code = parameters["code"][0]

    with session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 0

    result = exchange(
        api,
        started["state"],
        code,
        verifier,
    )

    assert result.status_code == 200

    data = result.json()

    assert data["user"]["email"] == identity.email
    assert data["user"]["role"] == "patient"
    assert data["token"] == data["access_token"]
    assert data["refresh_token"]

    assert result.headers["cache-control"] == (
        "no-store"
    )

    profile = api.get(
        "/me",
        headers={
            "Authorization": (
                f"Bearer {data['access_token']}"
            ),
        },
    )

    assert profile.status_code == 200

    assert profile.json()["id"] == (
        data["user"]["id"]
    )


def test_callback_replay_rejected(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    api, _ = client

    mock_google(monkeypatch, identity)

    started, _ = begin(api)

    first = callback(api, started["state"])

    assert first.status_code == 303

    second = callback(api, started["state"])

    assert second.status_code == 400


def test_handoff_replay_rejected(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    api, _ = client

    mock_google(monkeypatch, identity)

    started, verifier = begin(api)

    parameters = redirect_parameters(
        callback(api, started["state"])
    )

    code = parameters["code"][0]

    assert exchange(
        api,
        started["state"],
        code,
        verifier,
    ).status_code == 200

    assert exchange(
        api,
        started["state"],
        code,
        verifier,
    ).status_code == 401


def test_wrong_verifier_rejected(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    api, _ = client

    mock_google(monkeypatch, identity)

    started, verifier = begin(api)

    parameters = redirect_parameters(
        callback(api, started["state"])
    )

    code = parameters["code"][0]

    assert exchange(
        api,
        started["state"],
        code,
        generate_social_token(),
    ).status_code == 401

    assert exchange(
        api,
        started["state"],
        code,
        verifier,
    ).status_code == 200


def test_wrong_state_rejected(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    api, _ = client

    mock_google(monkeypatch, identity)

    started, verifier = begin(api)

    parameters = redirect_parameters(
        callback(api, started["state"])
    )

    code = parameters["code"][0]

    assert exchange(
        api,
        generate_social_token(),
        code,
        verifier,
    ).status_code == 401

    assert exchange(
        api,
        started["state"],
        code,
        verifier,
    ).status_code == 200


def test_cancelled_authentication(
    client,
    configured_google,
):
    api, session_factory = client

    started, _ = begin(api)

    response = api.get(
        "/auth/social/google/callback",
        params={
            "state": started["state"],
            "error": "access_denied",
        },
        follow_redirects=False,
    )

    parameters = redirect_parameters(response)

    assert parameters["error"] == ["cancelled"]

    assert "code" not in parameters

    with session_factory() as db:
        flow = db.get(
            SocialFlow,
            hash_social_token(started["state"]),
        )

        assert flow.status == "failed"
        assert flow.nonce is None
        assert flow.provider_verifier is None


def test_returning_browser_patient(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    api, session_factory = client

    mock_google(monkeypatch, identity)

    user_ids = []
    session_ids = []

    for _ in range(2):
        started, verifier = begin(api)

        parameters = redirect_parameters(
            callback(api, started["state"])
        )

        response = exchange(
            api,
            started["state"],
            parameters["code"][0],
            verifier,
        )

        assert response.status_code == 200

        data = response.json()

        user_ids.append(data["user"]["id"])
        session_ids.append(data["session_id"])

    assert user_ids[0] == user_ids[1]
    assert session_ids[0] != session_ids[1]

    with session_factory() as db:
        assert db.scalar(
            select(func.count()).select_from(User)
        ) == 1

        assert db.scalar(
            select(func.count())
            .select_from(SocialIdentity)
        ) == 1

        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 2


# ==========================================
# Browser authentication security
# ==========================================


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"code_challenge": "short"},
        {"code_challenge": None},
        {"code_challenge": "!" * 43},
        {"code_challenge": "a" * 44},
        {
            "code_challenge": "a" * 43,
            "role": "admin",
        },
    ],
)
def test_invalid_start_requests(
    client,
    configured_google,
    payload,
):
    api, session_factory = client

    response = api.post(
        "/auth/social/google/start",
        json=payload,
    )

    assert response.status_code == 422

    assert response.headers["cache-control"] == (
        "no-store"
    )

    assert response.headers["referrer-policy"] == (
        "no-referrer"
    )

    with session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(SocialFlow)
        ) == 0


def test_validation_does_not_expose_credentials(
    client,
):
    api, _ = client

    secret = "sensitive-test-value"

    response = api.post(
        "/auth/social/exchange",
        json={
            "state": secret,
            "code": secret,
            "code_verifier": secret,
            "unexpected-secret-field": secret,
        },
    )

    assert response.status_code == 422

    assert secret not in response.text

    assert (
        "unexpected-secret-field"
        not in response.text
    )

    errors = response.json()["detail"]

    for error in errors:
        assert set(error) == {
            "type",
            "loc",
            "msg",
        }

    locations = [
        error["loc"]
        for error in errors
    ]

    assert ["body", "state"] in locations
    assert ["body", "code"] in locations
    assert ["body", "code_verifier"] in locations

    assert [
        "body",
        "unknown_field",
    ] in locations


def test_invalid_callback_validation(
    client,
):
    api, _ = client

    response = api.get(
        "/auth/social/google/callback",
        params={
            "state": "secret-invalid-state",
            "code": "secret-provider-code",
        },
        follow_redirects=False,
    )

    assert response.status_code == 422

    assert "secret-invalid-state" not in response.text
    assert "secret-provider-code" not in response.text

    assert response.headers["cache-control"] == (
        "no-store"
    )

    assert response.headers["referrer-policy"] == (
        "no-referrer"
    )


def test_unknown_callback_state(
    client,
    configured_google,
):
    api, _ = client

    response = callback(
        api,
        generate_social_token(),
    )

    assert response.status_code == 400

    assert "location" not in response.headers


def test_callback_cannot_redirect_to_external_site(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    api, _ = client

    mock_google(monkeypatch, identity)

    started, _ = begin(api)

    response = api.get(
        "/auth/social/google/callback",
        params={
            "state": started["state"],
            "code": "synthetic-provider-code",
            "redirect_uri": "https://evil.example.com",
            "next": "https://evil.example.com",
        },
        follow_redirects=False,
    )

    parameters = redirect_parameters(response)

    assert set(parameters) == {"state", "code"}

    assert "evil.example.com" not in (
        response.headers["location"]
    )


def test_missing_provider_code(
    client,
    configured_google,
):
    api, session_factory = client

    started, _ = begin(api)

    response = api.get(
        "/auth/social/google/callback",
        params={"state": started["state"]},
        follow_redirects=False,
    )

    parameters = redirect_parameters(response)

    assert parameters["error"] == ["unavailable"]

    assert "code" not in parameters

    with session_factory() as db:
        flow = db.get(
            SocialFlow,
            hash_social_token(started["state"]),
        )

        assert flow.status == "failed"
        assert flow.nonce is None
        assert flow.provider_verifier is None


def test_provider_error_is_sanitized(
    client,
    configured_google,
):
    api, _ = client

    started, _ = begin(api)

    response = api.get(
        "/auth/social/google/callback",
        params={
            "state": started["state"],
            "error": "sensitive-provider-error",
        },
        follow_redirects=False,
    )

    parameters = redirect_parameters(response)

    assert parameters["error"] == ["unavailable"]

    assert "sensitive-provider-error" not in (
        response.headers["location"]
    )


def test_provider_verification_failure(
    client,
    configured_google,
    monkeypatch,
):
    from app.core.social_identity import (
        InvalidSocialIdentityError,
    )

    api, session_factory = client

    def reject_identity(*args, **kwargs):
        raise InvalidSocialIdentityError(
            "Sensitive provider details"
        )

    monkeypatch.setattr(
        social_auth,
        "exchange_google_authorization_code",
        reject_identity,
    )

    started, _ = begin(api)

    response = callback(api, started["state"])

    parameters = redirect_parameters(response)

    assert parameters["error"] == ["unavailable"]

    assert "Sensitive" not in (
        response.headers["location"]
    )

    with session_factory() as db:
        assert db.scalar(
            select(func.count()).select_from(User)
        ) == 0

        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 0


def test_email_collision_does_not_link_account(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    from app.models import UserRole

    api, session_factory = client

    with session_factory() as db:
        db.add(
            User(
                full_name="Existing Patient",
                email=identity.email,
                password_hash="test-placeholder",
                role=UserRole.PATIENT,
                is_active=True,
            )
        )

        db.commit()

    mock_google(monkeypatch, identity)

    started, _ = begin(api)

    parameters = redirect_parameters(
        callback(api, started["state"])
    )

    assert parameters["error"] == ["email_in_use"]

    assert "code" not in parameters

    with session_factory() as db:
        assert db.scalar(
            select(func.count()).select_from(User)
        ) == 1

        assert db.scalar(
            select(func.count())
            .select_from(SocialIdentity)
        ) == 0

        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 0


def test_disabled_linked_account(
    client,
    configured_google,
    identity,
    monkeypatch,
):
    api, session_factory = client

    mock_google(monkeypatch, identity)

    started, _ = begin(api)

    redirect_parameters(
        callback(api, started["state"])
    )

    with session_factory() as db:
        user = db.scalar(
            select(User).where(
                User.email == identity.email
            )
        )

        user.is_active = False

        db.commit()

    second, _ = begin(api)

    parameters = redirect_parameters(
        callback(api, second["state"])
    )

    assert parameters["error"] == [
        "account_unavailable"
    ]

    assert "code" not in parameters

    with session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 0


@pytest.mark.parametrize(
    "role",
    ["caregiver", "coordinator", "admin"],
)
def test_nonpatient_browser_authentication_rejected(
    client,
    configured_google,
    identity,
    monkeypatch,
    role,
):
    from app.models import UserRole

    api, session_factory = client

    mock_google(monkeypatch, identity)

    started, _ = begin(api)

    redirect_parameters(
        callback(api, started["state"])
    )

    with session_factory() as db:
        user = db.scalar(
            select(User).where(
                User.email == identity.email
            )
        )

        user.role = UserRole(role)

        db.commit()

    second, _ = begin(api)

    parameters = redirect_parameters(
        callback(api, second["state"])
    )

    assert parameters["error"] == [
        "account_unavailable"
    ]

    assert "code" not in parameters

    with session_factory() as db:
        assert db.scalar(
            select(func.count())
            .select_from(AuthSession)
        ) == 0
