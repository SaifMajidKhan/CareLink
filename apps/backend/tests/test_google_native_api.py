from uuid import uuid4

import pytest

from sqlalchemy import func, select

from app.api import social_auth

from app.core.social_config import (
    SocialProviderUnavailableError,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
    VerifiedSocialIdentity,
)

from app.models import (
    User,
    UserRole,
    SocialIdentity,
    SocialFlow,
    AuthSession,
    AuthRefreshToken,
)

from tests.test_registration import client


SERVER_ID = "server.apps.googleusercontent.com"

ANDROID_ID = "android.apps.googleusercontent.com"

TOKEN = "synthetic.header." + "x" * 64

ENDPOINT = "/auth/social/google/native"


@pytest.fixture(autouse=True)
def clean_configuration(monkeypatch):
    for name in (
        "GOOGLE_CLIENT_IDS",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_NATIVE_CLIENT_IDS",
        "FACEBOOK_APP_ID",
        "FACEBOOK_APP_SECRET",
        "FACEBOOK_GRAPH_VERSION",
        "PUBLIC_API_URL",
        "RENDER_EXTERNAL_URL",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def configured_native(monkeypatch):
    monkeypatch.setenv(
        "GOOGLE_CLIENT_IDS",
        SERVER_ID,
    )

    monkeypatch.setenv(
        "GOOGLE_CLIENT_ID",
        SERVER_ID,
    )

    monkeypatch.setenv(
        "GOOGLE_NATIVE_CLIENT_IDS",
        ANDROID_ID,
    )


@pytest.fixture
def identity():
    return VerifiedSocialIdentity(
        provider="google",
        subject=f"native-{uuid4().hex}",
        email=f"native-{uuid4().hex}@example.com",
        full_name="Native API Patient",
    )


@pytest.fixture
def verified_native(
    monkeypatch,
    configured_native,
    identity,
):
    def verify(token):
        assert token == TOKEN
        return identity

    monkeypatch.setattr(
        social_auth,
        "verify_native_google_identity",
        verify,
    )


def login(api):
    return api.post(
        ENDPOINT,
        json={"id_token": TOKEN},
    )


def assert_private(response):
    assert response.headers["cache-control"] == (
        "no-store"
    )

    assert response.headers["pragma"] == (
        "no-cache"
    )

    assert response.headers["referrer-policy"] == (
        "no-referrer"
    )


def counts(session_factory):
    with session_factory() as db:
        return tuple(
            db.scalar(
                select(func.count())
                .select_from(model)
            )
            for model in (
                User,
                SocialIdentity,
                AuthSession,
                AuthRefreshToken,
                SocialFlow,
            )
        )


def test_unconfigured_native_provider(client):
    api, session_factory = client

    response = login(api)

    assert response.status_code == 503

    assert_private(response)

    assert counts(session_factory) == (
        0, 0, 0, 0, 0
    )


def test_native_only_availability(
    client,
    configured_native,
):
    api, _ = client

    response = api.get("/auth/providers")

    assert response.status_code == 200

    assert response.json()["google"] == {
        "available": False,
        "native_available": True,
    }

    assert_private(response)


def test_both_google_modes_available(
    client,
    configured_native,
    monkeypatch,
):
    api, _ = client

    monkeypatch.setenv(
        "GOOGLE_CLIENT_SECRET",
        "synthetic-secret",
    )

    monkeypatch.setenv(
        "PUBLIC_API_URL",
        "https://api.example.com",
    )

    response = api.get("/auth/providers")

    assert response.status_code == 200

    assert response.json()["google"] == {
        "available": True,
        "native_available": True,
    }


def test_native_registration(
    client,
    verified_native,
    identity,
):
    api, session_factory = client

    response = login(api)

    assert response.status_code == 200

    assert_private(response)

    data = response.json()

    assert data["user"]["email"] == identity.email
    assert data["user"]["role"] == "patient"

    assert data["token"] == data["access_token"]

    assert data["refresh_token"]
    assert data["session_id"]
    assert data["session_expires_at"]

    assert counts(session_factory) == (
        1, 1, 1, 1, 0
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


def test_returning_native_patient(
    client,
    verified_native,
):
    api, session_factory = client

    first = login(api)
    second = login(api)

    assert first.status_code == 200
    assert second.status_code == 200

    first_data = first.json()
    second_data = second.json()

    assert first_data["user"]["id"] == (
        second_data["user"]["id"]
    )

    assert first_data["session_id"] != (
        second_data["session_id"]
    )

    assert counts(session_factory) == (
        1, 1, 2, 2, 0
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"id_token": None},
        {"id_token": 123},
        {"id_token": "short"},
        {"id_token": "x" * 16385},
        {"id_token": TOKEN, "role": "admin"},
        {
            "id_token": TOKEN,
            "email": "forged@example.com",
        },
        {
            "id_token": TOKEN,
            "subject": "forged-subject",
        },
    ],
)
def test_invalid_native_requests(
    client,
    configured_native,
    monkeypatch,
    payload,
):
    api, session_factory = client

    def unexpected_verification(*args, **kwargs):
        pytest.fail(
            "Invalid request reached verifier"
        )

    monkeypatch.setattr(
        social_auth,
        "verify_native_google_identity",
        unexpected_verification,
    )

    response = api.post(
        ENDPOINT,
        json=payload,
    )

    assert response.status_code == 422

    assert_private(response)

    assert TOKEN not in response.text

    assert counts(session_factory) == (
        0, 0, 0, 0, 0
    )


def test_validation_hides_sensitive_values(client):
    api, _ = client

    response = api.post(
        ENDPOINT,
        json={
            "id_token": "private-marker",
            "private-field-name": "private-marker",
        },
    )

    assert response.status_code == 422

    assert "private-marker" not in response.text

    assert "private-field-name" not in response.text

    locations = [
        error["loc"]
        for error in response.json()["detail"]
    ]

    assert ["body", "id_token"] in locations

    assert [
        "body", "unknown_field"
    ] in locations

    assert_private(response)


@pytest.mark.parametrize(
    "exception,status",
    [
        (
            InvalidSocialIdentityError,
            401,
        ),
        (
            SocialProviderUnavailableError,
            503,
        ),
    ],
)
def test_provider_failure(
    client,
    configured_native,
    monkeypatch,
    exception,
    status,
):
    api, session_factory = client

    def reject(*args, **kwargs):
        raise exception(
            "Sensitive provider information"
        )

    monkeypatch.setattr(
        social_auth,
        "verify_native_google_identity",
        reject,
    )

    response = login(api)

    assert response.status_code == status

    assert_private(response)

    assert "Sensitive" not in response.text

    assert counts(session_factory) == (
        0, 0, 0, 0, 0
    )


def test_existing_email_not_linked(
    client,
    verified_native,
    identity,
):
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

    before = counts(session_factory)

    response = login(api)

    assert response.status_code == 409

    assert response.json()["detail"] == (
        "email_in_use"
    )

    assert_private(response)

    assert counts(session_factory) == before


@pytest.mark.parametrize(
    "role",
    [
        UserRole.CAREGIVER,
        UserRole.COORDINATOR,
        UserRole.ADMIN,
    ],
)
def test_nonpatient_native_account(
    client,
    verified_native,
    identity,
    role,
):
    api, session_factory = client

    assert login(api).status_code == 200

    with session_factory() as db:
        user = db.scalar(
            select(User).where(
                User.email == identity.email
            )
        )

        user.role = role

        db.commit()

    before = counts(session_factory)

    response = login(api)

    assert response.status_code == 403

    assert response.json()["detail"] == (
        "account_unavailable"
    )

    assert_private(response)

    assert counts(session_factory) == before


def test_disabled_native_account(
    client,
    verified_native,
    identity,
):
    api, session_factory = client

    assert login(api).status_code == 200

    with session_factory() as db:
        user = db.scalar(
            select(User).where(
                User.email == identity.email
            )
        )

        user.is_active = False

        db.commit()

    before = counts(session_factory)

    response = login(api)

    assert response.status_code == 403

    assert_private(response)

    assert counts(session_factory) == before

@pytest.mark.parametrize(
    "native_first",
    [True, False],
)
def test_browser_native_account_continuity(
    client,
    verified_native,
    identity,
    monkeypatch,
    native_first,
):
    from urllib.parse import parse_qs, urlsplit

    from app.core.social_tokens import (
        create_pkce_challenge,
        generate_social_token,
    )

    api, session_factory = client

    monkeypatch.setenv(
        "GOOGLE_CLIENT_SECRET",
        "synthetic-secret",
    )

    monkeypatch.setenv(
        "PUBLIC_API_URL",
        "https://api.example.com",
    )

    monkeypatch.setattr(
        social_auth,
        "exchange_google_authorization_code",
        lambda *args, **kwargs: identity,
    )

    def browser_login():
        verifier = generate_social_token()

        started = api.post(
            "/auth/social/google/start",
            json={
                "code_challenge": (
                    create_pkce_challenge(verifier)
                ),
            },
        )

        assert started.status_code == 200

        state = started.json()["state"]

        callback = api.get(
            "/auth/social/google/callback",
            params={
                "state": state,
                "code": "synthetic-provider-code",
            },
            follow_redirects=False,
        )

        assert callback.status_code == 303

        parameters = parse_qs(
            urlsplit(
                callback.headers["location"]
            ).query
        )

        assert parameters["state"] == [state]

        return api.post(
            "/auth/social/exchange",
            json={
                "state": state,
                "code": parameters["code"][0],
                "code_verifier": verifier,
            },
        )

    if native_first:
        first = login(api)
        second = browser_login()
    else:
        first = browser_login()
        second = login(api)

    assert first.status_code == 200
    assert second.status_code == 200

    first_data = first.json()
    second_data = second.json()

    assert first_data["user"]["id"] == (
        second_data["user"]["id"]
    )

    assert first_data["session_id"] != (
        second_data["session_id"]
    )

    assert counts(session_factory) == (
        1, 1, 2, 2, 1
    )

    for data in (
        first_data,
        second_data,
    ):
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
            first_data["user"]["id"]
        )

    with session_factory() as db:
        flow = db.scalar(
            select(SocialFlow)
        )

        assert flow.status == "consumed"

        assert flow.handoff_digest is None

        assert flow.nonce is None

        assert flow.provider_verifier is None