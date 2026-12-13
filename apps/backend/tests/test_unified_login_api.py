
from uuid import UUID

import pytest
from sqlalchemy import select, func

from app.models import (
    User,
    AuthSession,
    AuthRefreshToken,
)
from app.core.jwt_handler import decode_access_token

from tests.test_registration import client


EMAIL = "unified-login@example.com"
PASSWORD = "SyntheticPassword123!"


@pytest.fixture
def login_account(client):
    test_client, TestSession = client

    response = test_client.post(
        "/auth/register",
        json={
            "full_name": "Unified Login User",
            "email": EMAIL,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 201

    return (
        test_client,
        TestSession,
        response.json(),
    )


def json_login(test_client, **overrides):
    payload = {
        "email": EMAIL,
        "password": PASSWORD,
    }

    payload.update(overrides)

    return test_client.post(
        "/auth/login",
        json=payload,
    )


def session_counts(TestSession):
    with TestSession() as db:
        return tuple(
            db.scalar(
                select(func.count()).select_from(model)
            )
            for model in (
                AuthSession,
                AuthRefreshToken,
            )
        )


def test_json_login_success(login_account):
    test_client, _, account = login_account

    response = json_login(test_client)

    assert response.status_code == 200

    data = response.json()

    assert data["access_token"]
    assert data["token"] == data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["refresh_token"]
    assert data["session_id"]
    assert data["session_expires_at"]

    assert data["user"]["id"] == account["id"]
    assert data["user"]["email"] == EMAIL
    assert data["user"]["name"] == "Unified Login User"
    assert data["user"]["full_name"] == data["user"]["name"]
    assert data["user"]["role"] == "patient"
    assert data["user"]["enabled"] is True


def test_json_login_creates_session(login_account):
    test_client, TestSession, _ = login_account

    before = session_counts(TestSession)

    response = json_login(test_client)

    assert response.status_code == 200

    assert session_counts(TestSession) == (
        before[0] + 1,
        before[1] + 1,
    )


def test_json_login_jwt_claims(login_account):
    test_client, _, account = login_account

    response = json_login(test_client)

    assert response.status_code == 200

    data = response.json()

    claims = decode_access_token(
        data["access_token"]
    )

    assert claims.user_id == UUID(account["id"])
    assert claims.session_id == UUID(data["session_id"])


def test_json_login_access_token_works(login_account):
    test_client, _, account = login_account

    login = json_login(test_client)

    assert login.status_code == 200

    response = test_client.get(
        "/auth/me",
        headers={
            "Authorization": (
                f"Bearer {login.json()['access_token']}"
            )
        },
    )

    assert response.status_code == 200
    assert response.json()["id"] == account["id"]


def test_json_login_refresh_token_works(login_account):
    test_client, _, _ = login_account

    login = json_login(test_client)

    assert login.status_code == 200

    data = login.json()

    response = test_client.post(
        "/auth/refresh",
        json={
            "refresh_token": data["refresh_token"]
        },
    )

    assert response.status_code == 200

    assert response.json()["session_id"] == data["session_id"]

    assert response.json()["refresh_token"] != (
        data["refresh_token"]
    )


def test_json_login_excludes_password(login_account):
    test_client, _, _ = login_account

    response = json_login(test_client)

    assert response.status_code == 200
    assert PASSWORD not in response.text
    assert "password_hash" not in response.json()["user"]
    assert "password" not in response.json()["user"]


def test_json_login_disables_caching(login_account):
    test_client, _, _ = login_account

    response = json_login(test_client)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "IncorrectPassword123!"},
        {"email": "nonexistent@example.com"},
        {"password": ""},
        {"password": "X" * 129},
    ],
)
def test_json_login_invalid_credentials(
    login_account,
    overrides,
):
    test_client, TestSession, _ = login_account

    before = session_counts(TestSession)

    response = json_login(
        test_client,
        **overrides,
    )

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid email or password"
    }

    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"

    assert session_counts(TestSession) == before


def test_json_login_disabled_account(login_account):
    test_client, TestSession, account = login_account

    with TestSession() as db:
        user = db.get(
            User,
            UUID(account["id"]),
        )

        user.is_active = False
        db.commit()

    before = session_counts(TestSession)

    response = json_login(test_client)

    assert response.status_code == 401
    assert session_counts(TestSession) == before


@pytest.mark.parametrize(
    "missing_field",
    ["email", "password"],
)
def test_json_login_missing_fields(
    login_account,
    missing_field,
):
    test_client, TestSession, _ = login_account

    payload = {
        "email": EMAIL,
        "password": PASSWORD,
    }

    del payload[missing_field]

    before = session_counts(TestSession)

    response = test_client.post(
        "/auth/login",
        json=payload,
    )

    assert response.status_code == 422

    assert any(
        error["loc"] == ["body", missing_field]
        and error["type"] == "missing"
        for error in response.json()["detail"]
    )

    assert session_counts(TestSession) == before


def test_json_login_invalid_email(login_account):
    test_client, _, _ = login_account

    response = json_login(
        test_client,
        email="PRIVATE_INVALID_EMAIL_MARKER",
    )

    assert response.status_code == 422
    assert "PRIVATE_INVALID_EMAIL_MARKER" not in response.text

    assert any(
        error["loc"] == ["body", "email"]
        for error in response.json()["detail"]
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("role", "admin"),
        ("enabled", True),
        ("PRIVATE_FIELD_MARKER", "PRIVATE_VALUE_MARKER"),
    ],
)
def test_json_login_rejects_extra_fields(
    login_account,
    field,
    value,
):
    test_client, TestSession, _ = login_account

    before = session_counts(TestSession)

    response = json_login(
        test_client,
        **{field: value},
    )

    assert response.status_code == 422

    assert any(
        error["loc"] == ["body", "unknown_field"]
        and error["type"] == "extra_forbidden"
        for error in response.json()["detail"]
    )

    assert "PRIVATE_FIELD_MARKER" not in response.text
    assert "PRIVATE_VALUE_MARKER" not in response.text

    assert session_counts(TestSession) == before


def test_json_login_malformed_json(login_account):
    test_client, _, _ = login_account

    response = test_client.post(
        "/auth/login",
        content='{"password":"PRIVATE_JSON_MARKER"',
        headers={
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 422
    assert "PRIVATE_JSON_MARKER" not in response.text

    assert response.json()["detail"][0]["type"] == (
        "json_invalid"
    )


@pytest.mark.parametrize(
    "payload",
    [[], "PRIVATE_BODY_MARKER", 123, None],
)
def test_json_login_rejects_non_object_body(
    login_account,
    payload,
):
    test_client, _, _ = login_account

    import json

    response = test_client.post(
        "/auth/login",
        content=json.dumps(payload),
        headers={
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 422
    assert "PRIVATE_BODY_MARKER" not in response.text


def test_json_login_validation_security(login_account):
    test_client, _, _ = login_account

    response = json_login(
        test_client,
        email="PRIVATE_EMAIL_MARKER",
        password="PRIVATE_PASSWORD_MARKER",
        PRIVATE_FIELD_MARKER="PRIVATE_VALUE_MARKER",
    )

    assert response.status_code == 422

    for marker in (
        "PRIVATE_EMAIL_MARKER",
        "PRIVATE_PASSWORD_MARKER",
        "PRIVATE_FIELD_MARKER",
        "PRIVATE_VALUE_MARKER",
    ):
        assert marker not in response.text

    for error in response.json()["detail"]:
        assert set(error) == {
            "type",
            "loc",
            "msg",
        }

    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"


def test_legacy_form_login_unchanged(login_account):
    test_client, _, _ = login_account

    response = test_client.post(
        "/auth/login",
        data={
            "username": EMAIL,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    assert set(response.json()) == {
        "access_token",
        "token_type",
        "refresh_token",
        "session_id",
        "session_expires_at",
    }


def test_legacy_form_login_with_oauth_fields(
    login_account,
):
    test_client, _, _ = login_account

    response = test_client.post(
        "/auth/login",
        data={
            "username": EMAIL,
            "password": PASSWORD,
            "grant_type": "password",
            "scope": "",
            "client_id": "synthetic-client",
            "client_secret": "synthetic-secret",
        },
    )

    assert response.status_code == 200


def test_legacy_form_login_invalid_grant_type(
    login_account,
):
    test_client, _, _ = login_account

    response = test_client.post(
        "/auth/login",
        data={
            "username": EMAIL,
            "password": PASSWORD,
            "grant_type": "PRIVATE_GRANT_MARKER",
        },
    )

    assert response.status_code == 422
    assert "PRIVATE_GRANT_MARKER" not in response.text

    assert any(
        error["loc"] == ["body", "grant_type"]
        for error in response.json()["detail"]
    )


def test_json_and_form_login_create_separate_sessions(
    login_account,
):
    test_client, TestSession, _ = login_account

    before = session_counts(TestSession)

    first = json_login(test_client)

    second = test_client.post(
        "/auth/login",
        data={
            "username": EMAIL,
            "password": PASSWORD,
        },
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert first.json()["session_id"] != (
        second.json()["session_id"]
    )

    assert session_counts(TestSession) == (
        before[0] + 2,
        before[1] + 2,
    )


def test_login_unsupported_content_type(login_account):
    test_client, TestSession, _ = login_account

    before = session_counts(TestSession)

    response = test_client.post(
        "/auth/login",
        content="PRIVATE_BODY_MARKER",
        headers={
            "Content-Type": "text/plain",
        },
    )

    assert response.status_code == 422
    assert "PRIVATE_BODY_MARKER" not in response.text
    assert session_counts(TestSession) == before


def test_json_login_caregiver(client):
    test_client, _ = client

    registration = test_client.post(
        "/auth/register/caregiver",
        json={
            "full_name": "Test Caregiver",
            "email": EMAIL,
            "password": PASSWORD,
        },
    )

    assert registration.status_code == 201

    response = json_login(test_client)

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "caregiver"

def test_login_openapi_documents_both_request_formats():
    from app.main import app

    operation = app.openapi()["paths"]["/auth/login"]["post"]

    content = operation["requestBody"]["content"]

    assert "application/json" in content
    assert "application/x-www-form-urlencoded" in content

    assert set(
        content["application/json"]["schema"]["required"]
    ) == {"email", "password"}

    assert set(
        content["application/x-www-form-urlencoded"]
        ["schema"]["required"]
    ) == {"username", "password"}


def test_login_openapi_documents_both_response_formats():
    from app.main import app

    operation = app.openapi()["paths"]["/auth/login"]["post"]

    schema = (
        operation["responses"]["200"]
        ["content"]["application/json"]["schema"]
    )

    references = {
        item["$ref"]
        for item in schema["anyOf"]
    }

    assert references == {
        "#/components/schemas/UnifiedTokenResponse",
        "#/components/schemas/TokenResponse",
    }


def test_login_openapi_documents_validation_response():
    from app.main import app

    schema = app.openapi()
    operation = schema["paths"]["/auth/login"]["post"]

    validation = (
        operation["responses"]["422"]
        ["content"]["application/json"]["schema"]
    )

    expected = {
        "$ref": "#/components/schemas/HTTPValidationError"
    }

    if "oneOf" in validation:
        assert expected in validation["oneOf"]
    else:
        assert validation == expected

    assert "HTTPValidationError" in (
        schema["components"]["schemas"]
    )


def test_login_openapi_validation_schema_excludes_secrets():
    from app.main import app

    schema = app.openapi()

    validation = (
        schema["components"]["schemas"]["ValidationError"]
    )

    assert set(validation["properties"]) == {
        "loc",
        "msg",
        "type",
    }

    assert set(validation["required"]) == {
        "loc",
        "msg",
        "type",
    }

    assert validation["additionalProperties"] is False
