
from uuid import UUID

import pytest
from sqlalchemy import select, func

from app.core.jwt_handler import decode_access_token
from app.core.refresh_tokens import hash_refresh_token

from app.models import (
    User,
    AuthSession,
    AuthRefreshToken,
)

from tests.test_registration import client


PASSWORD = "SyntheticPassword123!"


def registration_payload(**overrides):
    payload = {
        "name": "Unified API User",
        "email": "unified-api@example.com",
        "password": PASSWORD,
        "role": "patient",
    }

    payload.update(overrides)

    return payload


def register(test_client, **overrides):
    return test_client.post(
        "/auth/register",
        json=registration_payload(**overrides),
    )


def database_counts(TestSession):
    with TestSession() as db:
        return tuple(
            db.scalar(
                select(func.count()).select_from(model)
            )
            for model in (
                User,
                AuthSession,
                AuthRefreshToken,
            )
        )


@pytest.mark.parametrize(
    "role",
    ["patient", "caregiver"],
)
def test_unified_registration_success(client, role):
    test_client, _ = client

    response = register(
        test_client,
        role=role,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["token"] == data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["refresh_token"]
    assert data["session_id"]
    assert data["session_expires_at"]

    user = data["user"]

    assert user["name"] == "Unified API User"
    assert user["full_name"] == user["name"]
    assert user["role"] == role
    assert user["enabled"] is True
    assert user["is_active"] is True


def test_registration_jwt_contains_correct_claims(client):
    test_client, _ = client

    response = register(test_client)

    assert response.status_code == 201

    data = response.json()

    claims = decode_access_token(
        data["access_token"]
    )

    assert claims.user_id == UUID(
        data["user"]["id"]
    )

    assert claims.session_id == UUID(
        data["session_id"]
    )


def test_registration_token_authenticates_profile(client):
    test_client, _ = client

    registration = register(test_client)

    assert registration.status_code == 201

    data = registration.json()

    response = test_client.get(
        "/auth/me",
        headers={
            "Authorization": (
                f"Bearer {data['access_token']}"
            )
        },
    )

    assert response.status_code == 200
    assert response.json()["id"] == data["user"]["id"]


def test_registration_refresh_token_works(client):
    test_client, _ = client

    registration = register(test_client)

    assert registration.status_code == 201

    original = registration.json()

    response = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": original["refresh_token"]
        },
    )

    assert response.status_code == 200

    renewed = response.json()

    assert renewed["session_id"] == original["session_id"]

    assert renewed["refresh_token"] != (
        original["refresh_token"]
    )


def test_registration_persists_account_and_session(client):
    test_client, TestSession = client

    before = database_counts(TestSession)

    response = register(test_client)

    assert response.status_code == 201

    after = database_counts(TestSession)

    assert after == tuple(
        count + 1 for count in before
    )


def test_registration_stores_only_refresh_token_hash(client):
    test_client, TestSession = client

    response = register(test_client)

    assert response.status_code == 201

    data = response.json()

    with TestSession() as db:
        token = db.scalar(
            select(AuthRefreshToken).where(
                AuthRefreshToken.session_id
                == UUID(data["session_id"])
            )
        )

        assert token is not None

        assert token.token_hash == hash_refresh_token(
            data["refresh_token"]
        )

        assert token.token_hash != data["refresh_token"]


def test_registration_response_excludes_password(client):
    test_client, _ = client

    response = register(test_client)

    assert response.status_code == 201

    assert PASSWORD not in response.text
    assert "password_hash" not in response.json()["user"]
    assert "password" not in response.json()["user"]


def test_registration_response_disables_caching(client):
    test_client, _ = client

    response = register(test_client)

    assert response.status_code == 201

    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"


def test_duplicate_registration_returns_conflict(client):
    test_client, TestSession = client

    first = register(test_client)

    assert first.status_code == 201

    before = database_counts(TestSession)

    second = register(test_client)

    assert second.status_code == 409
    assert second.json()["detail"] == (
        "Email already registered"
    )

    assert database_counts(TestSession) == before

    assert second.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "coordinator",
        "care_coordinator",
        "unknown",
        "",
        None,
    ],
)
def test_registration_rejects_privileged_roles(client, role):
    test_client, TestSession = client

    before = database_counts(TestSession)

    response = register(
        test_client,
        role=role,
    )

    assert response.status_code == 422

    assert database_counts(TestSession) == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("enabled", True),
        ("is_active", True),
        ("is_admin", True),
        ("password_hash", "synthetic-hash"),
        ("full_name", "Conflicting Name"),
    ],
)
def test_registration_rejects_extra_fields(
    client,
    field,
    value,
):
    test_client, TestSession = client

    before = database_counts(TestSession)

    response = register(
        test_client,
        **{field: value},
    )

    assert response.status_code == 422

    assert database_counts(TestSession) == before


def test_registration_requires_role(client):
    test_client, TestSession = client

    payload = registration_payload()
    del payload["role"]

    before = database_counts(TestSession)

    response = test_client.post(
        "/auth/register",
        json=payload,
    )

    assert response.status_code == 422

    assert database_counts(TestSession) == before


def test_registration_validation_does_not_expose_secrets(
    client,
):
    test_client, _ = client

    response = register(
        test_client,
        role="admin",
        password="PRIVATE_PASSWORD_MARKER",
        PRIVATE_FIELD_MARKER="PRIVATE_VALUE_MARKER",
    )

    assert response.status_code == 422

    for marker in (
        "PRIVATE_PASSWORD_MARKER",
        "PRIVATE_FIELD_MARKER",
        "PRIVATE_VALUE_MARKER",
    ):
        assert marker not in response.text

    for error in response.json()["detail"]:
        assert set(error) == {
            "loc",
            "msg",
            "type",
        }

    assert response.headers["cache-control"] == "no-store"


def test_legacy_registration_remains_compatible(client):
    test_client, TestSession = client

    before = database_counts(TestSession)

    response = test_client.post(
        "/auth/register",
        json={
            "full_name": "Legacy Patient",
            "email": "legacy@example.com",
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["full_name"] == "Legacy Patient"
    assert data["role"] == "patient"

    assert "access_token" not in data
    assert "refresh_token" not in data
    assert "user" not in data

    assert database_counts(TestSession) == (
        before[0] + 1,
        before[1],
        before[2],
    )


@pytest.mark.parametrize(
    "unified_first",
    [True, False],
)
def test_registration_contracts_share_email_uniqueness(
    client,
    unified_first,
):
    test_client, TestSession = client

    legacy = {
        "full_name": "Legacy Patient",
        "email": "unified-api@example.com",
        "password": PASSWORD,
    }

    unified = registration_payload()

    first, second = (
        (unified, legacy)
        if unified_first
        else (legacy, unified)
    )

    response = test_client.post(
        "/auth/register",
        json=first,
    )

    assert response.status_code == 201

    before = database_counts(TestSession)

    response = test_client.post(
        "/auth/register",
        json=second,
    )

    assert response.status_code == 409

    assert database_counts(TestSession) == before


@pytest.mark.parametrize(
    "password",
    [
        "X9!zQ",
        "PRIVATE_PASSWORD_MARKER" * 10,
    ],
)
def test_unified_password_error_location(
    client,
    password,
):
    test_client, _ = client

    response = register(
        test_client,
        password=password,
    )

    assert response.status_code == 422
    assert password not in response.text

    errors = response.json()["detail"]

    assert any(
        error["loc"] == ["body", "password"]
        for error in errors
    )

    assert all(
        error["loc"] == ["body", "password"]
        for error in errors
    )


def test_unified_role_error_location(client):
    test_client, _ = client

    response = register(
        test_client,
        role="PRIVATE_ROLE_MARKER",
    )

    assert response.status_code == 422
    assert "PRIVATE_ROLE_MARKER" not in response.text

    assert any(
        error["loc"] == ["body", "role"]
        and error["type"] == "literal_error"
        for error in response.json()["detail"]
    )


@pytest.mark.parametrize(
    "field",
    [
        "PRIVATE_FIELD_MARKER",
        "UserCreate",
        "UnifiedRegistrationRequest",
    ],
)
def test_unified_extra_field_error_location(
    client,
    field,
):
    test_client, _ = client

    response = register(
        test_client,
        **{field: "PRIVATE_VALUE_MARKER"},
    )

    assert response.status_code == 422

    assert field not in response.text
    assert "PRIVATE_VALUE_MARKER" not in response.text

    assert any(
        error["loc"] == ["body", "unknown_field"]
        and error["type"] == "extra_forbidden"
        for error in response.json()["detail"]
    )


def test_legacy_validation_excludes_unified_errors(client):
    test_client, _ = client

    response = test_client.post(
        "/auth/register",
        json={
            "full_name": "Legacy Patient",
            "email": "legacy@example.com",
            "password": "short",
        },
    )

    assert response.status_code == 422

    errors = response.json()["detail"]

    assert errors

    assert all(
        error["loc"] == ["body", "password"]
        for error in errors
    )
