
from uuid import UUID

import pytest

from app.main import app
from app.models import AuthSession

from tests.test_registration import client


PASSWORD = "SyntheticLogoutPassword123!"


@pytest.fixture(params=["patient", "caregiver"])
def logout_account(client, request):
    test_client, TestSession = client

    response = test_client.post(
        "/auth/register",
        json={
            "name": "Logout Test User",
            "email": "logout@example.com",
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
        "Authorization": f"Bearer {token}",
    }


# ==========================================
# Logout compatibility
# ==========================================


@pytest.mark.parametrize(
    "body",
    [None, {}],
    ids=["empty-body", "json-object"],
)
def test_logout_success(logout_account, body):
    test_client, _, account = logout_account

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            account["access_token"]
        ),
        json=body,
    )

    assert response.status_code == 200

    assert response.json() == {
        "signed_out": True,
    }


def test_logout_persists_revocation(logout_account):
    test_client, TestSession, account = logout_account

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200

    with TestSession() as db:
        session = db.get(
            AuthSession,
            UUID(account["session_id"]),
        )

        assert session is not None
        assert session.revoked_at is not None


def test_logout_disables_caching(logout_account):
    test_client, _, account = logout_account

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            account["access_token"]
        ),
    )

    assert response.status_code == 200

    assert response.headers["Cache-Control"] == (
        "no-store"
    )

    assert response.headers["Pragma"] == "no-cache"


# ==========================================
# Credential invalidation
# ==========================================


@pytest.mark.parametrize(
    "path",
    ["/me", "/auth/me"],
)
def test_logout_invalidates_access_token(
    logout_account,
    path,
):
    test_client, _, account = logout_account

    headers = authorization(
        account["access_token"]
    )

    assert test_client.get(
        path,
        headers=headers,
    ).status_code == 200

    assert test_client.post(
        "/auth/logout",
        headers=headers,
    ).status_code == 200

    response = test_client.get(
        path,
        headers=headers,
    )

    assert response.status_code == 401


def test_logout_invalidates_refresh_token(
    logout_account,
):
    test_client, _, account = logout_account

    assert test_client.post(
        "/auth/logout",
        headers=authorization(
            account["access_token"]
        ),
    ).status_code == 200

    response = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": account["refresh_token"],
        },
    )

    assert response.status_code == 401


def test_repeated_logout_is_idempotent(
    logout_account,
):
    test_client, TestSession, account = logout_account

    headers = authorization(
        account["access_token"]
    )

    first = test_client.post(
        "/auth/logout",
        headers=headers,
    )

    assert first.status_code == 200

    session_id = UUID(account["session_id"])

    with TestSession() as db:
        original_timestamp = db.get(
            AuthSession,
            session_id,
        ).revoked_at

    second = test_client.post(
        "/auth/logout",
        headers=headers,
    )

    assert second.status_code == 200
    assert second.json() == first.json()

    with TestSession() as db:
        session = db.get(
            AuthSession,
            session_id,
        )

        assert session.revoked_at == original_timestamp


# ==========================================
# Authentication failures
# ==========================================


@pytest.mark.parametrize(
    "header",
    [
        None,
        "Bearer invalid-token",
        "Basic invalid-credentials",
        "Bearer",
    ],
)
def test_logout_requires_valid_access_token(
    client,
    header,
):
    test_client, _ = client

    headers = (
        {"Authorization": header}
        if header is not None
        else {}
    )

    response = test_client.post(
        "/auth/logout",
        headers=headers,
    )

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


def test_refresh_token_cannot_authorize_logout(
    logout_account,
):
    test_client, _, account = logout_account

    response = test_client.post(
        "/auth/logout",
        headers=authorization(
            account["refresh_token"]
        ),
    )

    assert response.status_code == 401

    assert test_client.get(
        "/me",
        headers=authorization(
            account["access_token"]
        ),
    ).status_code == 200


# ==========================================
# OpenAPI compatibility
# ==========================================


def test_logout_openapi_requires_bearer_token():
    operation = app.openapi()["paths"][
        "/auth/logout"
    ]["post"]

    assert operation["security"] == [
        {"HTTPBearer": []}
    ]


def test_logout_openapi_response_schema():
    operation = app.openapi()["paths"][
        "/auth/logout"
    ]["post"]

    schema = operation["responses"]["200"][
        "content"
    ]["application/json"]["schema"]

    assert schema["$ref"] == (
        "#/components/schemas/LogoutResponse"
    )
