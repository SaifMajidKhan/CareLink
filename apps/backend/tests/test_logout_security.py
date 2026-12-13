
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
import pytest

from app.core.jwt_handler import (
    create_access_token,
    get_jwt_secret,
)
from app.core.security import hash_password
from app.main import app
from app.models import AuthSession, User, UserRole

from tests.test_registration import client


PASSWORD = "SyntheticLogoutSecurity123!"


def authorization(token):
    return {
        "Authorization": f"Bearer {token}",
    }


def register_account(
    test_client,
    email="logout-security@example.com",
):
    response = test_client.post(
        "/auth/register",
        json={
            "name": "Logout Security User",
            "email": email,
            "password": PASSWORD,
            "role": "patient",
        },
    )

    assert response.status_code == 201

    return response.json()


def login_account(test_client, email):
    response = test_client.post(
        "/auth/login",
        json={
            "email": email,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    return response.json()


def assert_session_revoked(
    TestSession,
    session_id,
    expected,
):
    with TestSession() as db:
        session = db.get(
            AuthSession,
            UUID(session_id),
        )

        assert session is not None

        assert (
            session.revoked_at is not None
        ) is expected


def assert_unauthorized(response):
    assert response.status_code == 401

    assert response.json() == {
        "detail": (
            "Invalid or expired authentication credentials"
        ),
    }

    assert response.headers["WWW-Authenticate"] == (
        "Bearer"
    )

    assert response.headers["Cache-Control"] == (
        "no-store"
    )

    assert response.headers["Pragma"] == "no-cache"


@pytest.fixture
def security_account(client):
    test_client, TestSession = client

    account = register_account(test_client)

    return test_client, TestSession, account


# ==========================================
# All-role logout compatibility
# ==========================================


@pytest.mark.parametrize(
    "role",
    list(UserRole),
    ids=lambda role: role.value,
)
def test_all_roles_can_logout(client, role):
    test_client, TestSession = client

    email = f"logout-{role.value}@example.com"

    with TestSession() as db:
        user = User(
            full_name="Logout Role User",
            email=email,
            password_hash=hash_password(PASSWORD),
            role=role,
            is_active=True,
        )

        db.add(user)
        db.commit()

    account = login_account(
        test_client,
        email,
    )

    assert account["user"]["role"] == role.value

    headers = authorization(
        account["access_token"]
    )

    response = test_client.post(
        "/auth/logout",
        headers=headers,
        json={},
    )

    assert response.status_code == 200

    assert response.json() == {
        "signed_out": True,
    }

    assert_session_revoked(
        TestSession,
        account["session_id"],
        True,
    )

    assert test_client.get(
        "/me",
        headers=headers,
    ).status_code == 401

    assert test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": account["refresh_token"],
        },
    ).status_code == 401


# ==========================================
# Independent session isolation
# ==========================================


def test_logout_preserves_second_device(
    security_account,
):
    test_client, TestSession, first = security_account

    second = login_account(
        test_client,
        first["user"]["email"],
    )

    assert first["session_id"] != second["session_id"]

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            first["access_token"]
        ),
    )

    assert response.status_code == 200

    assert_session_revoked(
        TestSession,
        first["session_id"],
        True,
    )

    assert_session_revoked(
        TestSession,
        second["session_id"],
        False,
    )

    assert test_client.get(
        "/me",
        headers=authorization(
            second["access_token"]
        ),
    ).status_code == 200

    renewed = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": second["refresh_token"],
        },
    )

    assert renewed.status_code == 200

    assert renewed.json()["session_id"] == (
        second["session_id"]
    )


def test_logout_preserves_other_user(
    security_account,
):
    test_client, TestSession, first = security_account

    second = register_account(
        test_client,
        email="other-logout-user@example.com",
    )

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            first["access_token"]
        ),
    )

    assert response.status_code == 200

    assert_session_revoked(
        TestSession,
        first["session_id"],
        True,
    )

    assert_session_revoked(
        TestSession,
        second["session_id"],
        False,
    )

    assert test_client.get(
        "/me",
        headers=authorization(
            second["access_token"]
        ),
    ).status_code == 200


def test_user_can_login_again_after_logout(
    security_account,
):
    test_client, TestSession, original = (
        security_account
    )

    assert test_client.post(
        "/auth/logout",
        headers=authorization(
            original["access_token"]
        ),
    ).status_code == 200

    renewed = login_account(
        test_client,
        original["user"]["email"],
    )

    assert renewed["session_id"] != (
        original["session_id"]
    )

    assert_session_revoked(
        TestSession,
        original["session_id"],
        True,
    )

    assert_session_revoked(
        TestSession,
        renewed["session_id"],
        False,
    )

    assert test_client.get(
        "/me",
        headers=authorization(
            renewed["access_token"]
        ),
    ).status_code == 200


# ==========================================
# Session ownership protection
# ==========================================


def test_mismatched_session_owner_is_rejected(
    security_account,
):
    test_client, TestSession, first = security_account

    second = register_account(
        test_client,
        email="logout-owner@example.com",
    )

    mismatched_token = create_access_token(
        user_id=UUID(first["user"]["id"]),
        session_id=UUID(second["session_id"]),
    )

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            mismatched_token
        ),
    )

    assert_unauthorized(response)

    assert_session_revoked(
        TestSession,
        first["session_id"],
        False,
    )

    assert_session_revoked(
        TestSession,
        second["session_id"],
        False,
    )


def test_unknown_session_is_rejected(
    security_account,
):
    test_client, TestSession, account = (
        security_account
    )

    token = create_access_token(
        user_id=UUID(account["user"]["id"]),
        session_id=uuid4(),
    )

    response = test_client.post(
        "/auth/logout",
        headers=authorization(token),
    )

    assert_unauthorized(response)

    assert_session_revoked(
        TestSession,
        account["session_id"],
        False,
    )


def test_unknown_user_is_rejected(
    security_account,
):
    test_client, TestSession, account = (
        security_account
    )

    token = create_access_token(
        user_id=uuid4(),
        session_id=UUID(account["session_id"]),
    )

    response = test_client.post(
        "/auth/logout",
        headers=authorization(token),
    )

    assert_unauthorized(response)

    assert_session_revoked(
        TestSession,
        account["session_id"],
        False,
    )


# ==========================================
# Expiration and account status
# ==========================================


def test_disabled_account_cannot_logout(
    security_account,
):
    test_client, TestSession, account = (
        security_account
    )

    with TestSession() as db:
        user = db.get(
            User,
            UUID(account["user"]["id"]),
        )

        user.is_active = False
        db.commit()

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert_unauthorized(response)

    assert_session_revoked(
        TestSession,
        account["session_id"],
        False,
    )


def test_expired_session_cannot_logout(
    security_account,
):
    test_client, TestSession, account = (
        security_account
    )

    now = datetime.now(timezone.utc)

    with TestSession() as db:
        session = db.get(
            AuthSession,
            UUID(account["session_id"]),
        )

        session.created_at = now - timedelta(days=31)
        session.expires_at = now - timedelta(days=1)

        db.commit()

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert_unauthorized(response)

    assert_session_revoked(
        TestSession,
        account["session_id"],
        False,
    )


def test_expired_access_token_cannot_logout(
    security_account,
):
    test_client, TestSession, account = (
        security_account
    )

    now = datetime.now(timezone.utc)

    expired_token = jwt.encode(
        {
            "sub": account["user"]["id"],
            "sid": account["session_id"],
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
            "type": "access",
        },
        get_jwt_secret(),
        algorithm="HS256",
    )

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            expired_token
        ),
    )

    assert_unauthorized(response)

    assert_session_revoked(
        TestSession,
        account["session_id"],
        False,
    )


# ==========================================
# Request body manipulation
# ==========================================


@pytest.mark.parametrize(
    "field",
    [
        "session_id",
        "user_id",
        "role",
        "signed_out",
        "refresh_token",
        "PRIVATE_LOGOUT_FIELD_MARKER",
    ],
)
def test_unexpected_logout_fields_are_rejected(
    security_account,
    field,
):
    test_client, TestSession, account = (
        security_account
    )

    marker = "PRIVATE_LOGOUT_VALUE_MARKER"

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            account["access_token"]
        ),
        json={
            field: marker,
        },
    )

    assert response.status_code == 422

    assert marker not in response.text

    assert (
        "PRIVATE_LOGOUT_FIELD_MARKER"
        not in response.text
    )

    assert response.headers["Cache-Control"] == (
        "no-store"
    )

    assert_session_revoked(
        TestSession,
        account["session_id"],
        False,
    )


def test_body_cannot_select_another_session(
    security_account,
):
    test_client, TestSession, first = security_account

    second = register_account(
        test_client,
        email="logout-target@example.com",
    )

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            first["access_token"]
        ),
        json={
            "session_id": second["session_id"],
            "user_id": second["user"]["id"],
        },
    )

    assert response.status_code == 422

    assert_session_revoked(
        TestSession,
        first["session_id"],
        False,
    )

    assert_session_revoked(
        TestSession,
        second["session_id"],
        False,
    )


@pytest.mark.parametrize(
    "body",
    [
        [],
        "unexpected",
        123,
        True,
    ],
)
def test_non_object_logout_body_is_rejected(
    security_account,
    body,
):
    test_client, TestSession, account = (
        security_account
    )

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            account["access_token"]
        ),
        json=body,
    )

    assert response.status_code == 422

    assert_session_revoked(
        TestSession,
        account["session_id"],
        False,
    )


def test_malformed_json_does_not_revoke_session(
    security_account,
):
    test_client, TestSession, account = (
        security_account
    )

    headers = authorization(
        account["access_token"]
    )

    headers["Content-Type"] = "application/json"

    response = test_client.post(
        "/auth/logout",
        headers=headers,
        content='{"PRIVATE_LOGOUT_MARKER":',
    )

    assert response.status_code == 422

    assert "PRIVATE_LOGOUT_MARKER" not in response.text

    assert_session_revoked(
        TestSession,
        account["session_id"],
        False,
    )


def test_explicit_null_body_is_accepted(
    security_account,
):
    test_client, TestSession, account = (
        security_account
    )

    headers = authorization(
        account["access_token"]
    )

    headers["Content-Type"] = "application/json"

    response = test_client.post(
        "/auth/logout",
        headers=headers,
        content="null",
    )

    assert response.status_code == 200

    assert response.json() == {
        "signed_out": True,
    }

    assert_session_revoked(
        TestSession,
        account["session_id"],
        True,
    )


# ==========================================
# Refresh rotation and logout
# ==========================================


def test_logout_invalidates_rotated_credentials(
    security_account,
):
    test_client, TestSession, original = (
        security_account
    )

    response = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": original["refresh_token"],
        },
    )

    assert response.status_code == 200

    renewed = response.json()

    assert renewed["session_id"] == (
        original["session_id"]
    )

    assert test_client.post(
        "/auth/logout",
        headers=authorization(
            renewed["access_token"]
        ),
    ).status_code == 200

    for credentials in (original, renewed):
        assert test_client.get(
            "/me",
            headers=authorization(
                credentials["access_token"]
            ),
        ).status_code == 401

        assert test_client.post(
            "/auth/refresh",
            json={
                "refresh_token": (
                    credentials["refresh_token"]
                ),
            },
        ).status_code == 401

    assert_session_revoked(
        TestSession,
        original["session_id"],
        True,
    )


# ==========================================
# OpenAPI request contract
# ==========================================


def test_logout_request_body_is_optional():
    operation = app.openapi()["paths"][
        "/auth/logout"
    ]["post"]

    request_body = operation["requestBody"]

    assert request_body.get("required", False) is False


def test_logout_schema_rejects_extra_fields():
    schema = app.openapi()["components"]["schemas"][
        "LogoutRequest"
    ]

    assert schema["type"] == "object"

    assert schema.get("properties", {}) == {}

    assert schema["additionalProperties"] is False

def test_logout_openapi_documents_authentication_failure():
    operation = app.openapi()["paths"][
        "/auth/logout"
    ]["post"]

    response = operation["responses"]["401"]

    assert response["description"] == (
        "Invalid or expired authentication credentials"
    )

    assert set(response["headers"]) == {
        "WWW-Authenticate",
        "Cache-Control",
        "Pragma",
    }

    schema = response["content"][
        "application/json"
    ]["schema"]

    assert schema["required"] == ["detail"]
    assert schema["properties"]["detail"]["type"] == "string"