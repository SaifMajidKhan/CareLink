
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app.models import User, AuthSession
from app.core.jwt_handler import create_access_token

from tests.test_registration import client


PASSWORD = "SyntheticPassword123!"


@pytest.fixture(params=["patient", "caregiver"])
def profile_account(client, request):
    test_client, TestSession = client

    response = test_client.post(
        "/auth/register",
        json={
            "name": "Unified Profile User",
            "email": "profile@example.com",
            "password": PASSWORD,
            "role": request.param,
        },
    )

    assert response.status_code == 201

    return (
        test_client,
        TestSession,
        response.json(),
    )


def authorization(token):
    return {
        "Authorization": f"Bearer {token}"
    }


def test_unified_profile_success(profile_account):
    test_client, _, account = profile_account

    response = test_client.get(
        "/me",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200

    profile = response.json()

    assert profile["id"] == account["user"]["id"]
    assert profile["email"] == "profile@example.com"
    assert profile["name"] == "Unified Profile User"
    assert profile["role"] == account["user"]["role"]
    assert profile["enabled"] is True


def test_unified_profile_compatible_aliases(
    profile_account,
):
    test_client, _, account = profile_account

    response = test_client.get(
        "/me",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200

    profile = response.json()

    assert profile["name"] == profile["full_name"]
    assert profile["enabled"] == profile["is_active"]


def test_profile_matches_registration_response(
    profile_account,
):
    test_client, _, account = profile_account

    response = test_client.get(
        "/me",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200
    assert response.json() == account["user"]


def test_profile_excludes_sensitive_fields(
    profile_account,
):
    test_client, _, account = profile_account

    response = test_client.get(
        "/me",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200

    assert set(response.json()) == {
        "id",
        "full_name",
        "name",
        "email",
        "role",
        "is_active",
        "enabled",
        "created_at",
        "condition",
    }

    assert PASSWORD not in response.text
    assert account["access_token"] not in response.text
    assert account["refresh_token"] not in response.text


def test_profile_disables_caching(profile_account):
    test_client, _, account = profile_account

    response = test_client.get(
        "/me",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"


def test_legacy_profile_contract_unchanged(
    profile_account,
):
    test_client, _, account = profile_account

    response = test_client.get(
        "/auth/me",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200

    assert set(response.json()) == {
        "id",
        "full_name",
        "email",
        "role",
        "is_active",
        "created_at",
    }


def test_both_profiles_return_same_user(
    profile_account,
):
    test_client, _, account = profile_account

    headers = authorization(
        account["access_token"]
    )

    legacy = test_client.get(
        "/auth/me",
        headers=headers,
    )

    unified = test_client.get(
        "/me",
        headers=headers,
    )

    assert legacy.status_code == 200
    assert unified.status_code == 200

    legacy_data = legacy.json()
    unified_data = unified.json()

    for field, value in legacy_data.items():
        assert unified_data[field] == value


def test_profile_reflects_database_updates(
    profile_account,
):
    test_client, TestSession, account = profile_account

    with TestSession() as db:
        user = db.get(
            User,
            UUID(account["user"]["id"]),
        )

        user.full_name = "Updated Profile Name"

        db.commit()

    response = test_client.get(
        "/me",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Profile Name"


def test_profile_accepts_refreshed_access_token(
    profile_account,
):
    test_client, _, account = profile_account

    refresh = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": account["refresh_token"]
        },
    )

    assert refresh.status_code == 200

    response = test_client.get(
        "/me",
        headers=authorization(
            refresh.json()["access_token"]
        ),
    )

    assert response.status_code == 200

    assert response.json()["id"] == account["user"]["id"]


@pytest.mark.parametrize(
    "path",
    ["/me", "/auth/me"],
)
def test_disabled_account_cannot_access_profile(
    profile_account,
    path,
):
    test_client, TestSession, account = profile_account

    with TestSession() as db:
        user = db.get(
            User,
            UUID(account["user"]["id"]),
        )

        user.is_active = False

        db.commit()

    response = test_client.get(
        path,
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "path",
    ["/me", "/auth/me"],
)
def test_revoked_session_cannot_access_profile(
    profile_account,
    path,
):
    test_client, TestSession, account = profile_account

    with TestSession() as db:
        session = db.get(
            AuthSession,
            UUID(account["session_id"]),
        )

        session.revoked_at = datetime.now(
            timezone.utc
        )

        db.commit()

    response = test_client.get(
        path,
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "path",
    ["/me", "/auth/me"],
)
def test_expired_session_cannot_access_profile(
    profile_account,
    path,
):
    test_client, TestSession, account = profile_account

    now = datetime.now(timezone.utc)

    with TestSession() as db:
        session = db.get(
            AuthSession,
            UUID(account["session_id"]),
        )

        session.created_at = now - timedelta(days=2)
        session.expires_at = now - timedelta(days=1)

        db.commit()

    response = test_client.get(
        path,
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "header",
    [
        None,
        "Bearer invalid-token",
        "Basic invalid-credentials",
        "Bearer",
    ],
)
def test_profile_requires_valid_authentication(
    client,
    header,
):
    test_client, _ = client

    headers = (
        {"Authorization": header}
        if header is not None
        else {}
    )

    response = test_client.get(
        "/me",
        headers=headers,
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_profile_rejects_mismatched_session_owner(
    profile_account,
):
    test_client, _, account = profile_account

    other = test_client.post(
        "/auth/register",
        json={
            "name": "Other Profile User",
            "email": "other-profile@example.com",
            "password": PASSWORD,
            "role": "patient",
        },
    )

    assert other.status_code == 201

    mismatched_token = create_access_token(
        user_id=UUID(other.json()["user"]["id"]),
        session_id=UUID(account["session_id"]),
    )

    response = test_client.get(
        "/me",
        headers=authorization(mismatched_token),
    )

    assert response.status_code == 401


def test_profile_openapi_requires_authentication():
    from app.main import app

    operation = app.openapi()["paths"]["/me"]["get"]

    assert operation["security"] == [
        {"HTTPBearer": []}
    ]


def test_profile_openapi_response_schema():
    from app.main import app

    operation = app.openapi()["paths"]["/me"]["get"]

    schema = (
        operation["responses"]["200"]
        ["content"]["application/json"]["schema"]
    )

    assert schema["$ref"] == (
        "#/components/schemas/UnifiedUserRead"
    )
