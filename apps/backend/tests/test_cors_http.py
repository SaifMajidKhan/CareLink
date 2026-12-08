
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.cors import configure_cors
from app.main import app
from tests.test_registration import client


ALLOWED_ORIGIN = "http://localhost:4200"

SECOND_ALLOWED_ORIGIN = (
    "http://127.0.0.1:4200"
)

UNTRUSTED_ORIGIN = (
    "https://untrusted.example.com"
)


@pytest.fixture
def cors_client(monkeypatch):
    """
    Isolated application for deterministic
    CORS middleware testing.
    """

    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        f"{ALLOWED_ORIGIN},"
        f"{SECOND_ALLOWED_ORIGIN}",
    )

    test_app = FastAPI()

    configure_cors(test_app)

    @test_app.get("/resource")
    def get_resource():
        return {"status": "ok"}

    @test_app.get("/failure")
    def server_failure():
        raise RuntimeError(
            "Synthetic server error"
        )

    with TestClient(
        test_app,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client


def preflight(
    test_client,
    origin,
    method="GET",
    headers="Authorization",
):
    return test_client.options(
        "/resource",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": headers,
        },
    )


@pytest.mark.parametrize(
    "origin",
    [
        ALLOWED_ORIGIN,
        SECOND_ALLOWED_ORIGIN,
    ],
)
def test_allowed_origin_receives_permission(
    cors_client,
    origin,
):
    response = cors_client.get(
        "/resource",
        headers={"Origin": origin},
    )

    assert response.status_code == 200

    assert (
        response.headers[
            "access-control-allow-origin"
        ]
        == origin
    )

    assert "origin" in (
        response.headers["vary"].lower()
    )


@pytest.mark.parametrize(
    "origin",
    [
        UNTRUSTED_ORIGIN,
        "null",
        "http://localhost:4201",
        "https://localhost:4200",
        "http://localhost:4200.evil.example",
        "http://localhost:4200/",
    ],
)
def test_untrusted_origin_receives_no_permission(
    cors_client,
    origin,
):
    response = cors_client.get(
        "/resource",
        headers={"Origin": origin},
    )

    assert response.status_code == 200

    assert (
        "access-control-allow-origin"
        not in response.headers
    )


@pytest.mark.parametrize(
    "method",
    ["GET", "POST", "PATCH", "DELETE"],
)
def test_allowed_method_preflight(
    cors_client,
    method,
):
    response = preflight(
        cors_client,
        ALLOWED_ORIGIN,
        method=method,
        headers="Authorization, Content-Type",
    )

    assert response.status_code == 200

    assert (
        response.headers[
            "access-control-allow-origin"
        ]
        == ALLOWED_ORIGIN
    )

    allowed_methods = {
        value.strip()
        for value in response.headers[
            "access-control-allow-methods"
        ].split(",")
    }

    assert allowed_methods == {
        "GET",
        "POST",
        "PATCH",
        "DELETE",
    }

    assert (
        response.headers[
            "access-control-max-age"
        ]
        == "600"
    )


@pytest.mark.parametrize(
    "method",
    ["PUT", "TRACE", "CONNECT"],
)
def test_disallowed_method_preflight(
    cors_client,
    method,
):
    response = preflight(
        cors_client,
        ALLOWED_ORIGIN,
        method=method,
    )

    assert response.status_code == 400
    assert "method" in response.text.lower()


@pytest.mark.parametrize(
    "headers",
    [
        "Authorization",
        "Content-Type",
        "authorization, content-type",
    ],
)
def test_allowed_request_headers(
    cors_client,
    headers,
):
    response = preflight(
        cors_client,
        ALLOWED_ORIGIN,
        headers=headers,
    )

    assert response.status_code == 200

    allowed_headers = {
        value.strip().lower()
        for value in response.headers[
            "access-control-allow-headers"
        ].split(",")
    }

    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers


@pytest.mark.parametrize(
    "headers",
    [
        "X-Admin-Override",
        "X-Custom-Token",
        "Authorization, X-Unapproved",
    ],
)
def test_disallowed_request_headers(
    cors_client,
    headers,
):
    response = preflight(
        cors_client,
        ALLOWED_ORIGIN,
        headers=headers,
    )

    assert response.status_code == 400
    assert "headers" in response.text.lower()


@pytest.mark.parametrize(
    "origin",
    [
        UNTRUSTED_ORIGIN,
        "null",
        "http://localhost:4201",
    ],
)
def test_untrusted_preflight_denied(
    cors_client,
    origin,
):
    response = preflight(
        cors_client,
        origin,
    )

    assert response.status_code == 400

    assert (
        "access-control-allow-origin"
        not in response.headers
    )


def test_request_without_origin(
    cors_client,
):
    response = cors_client.get(
        "/resource"
    )

    assert response.status_code == 200

    assert (
        "access-control-allow-origin"
        not in response.headers
    )


def test_cookie_credentials_not_enabled(
    cors_client,
):
    response = cors_client.get(
        "/resource",
        headers={
            "Origin": ALLOWED_ORIGIN,
        },
    )

    assert response.status_code == 200

    assert (
        "access-control-allow-credentials"
        not in response.headers
    )


def test_preflight_credentials_not_enabled(
    cors_client,
):
    response = preflight(
        cors_client,
        ALLOWED_ORIGIN,
    )

    assert response.status_code == 200

    assert (
        "access-control-allow-credentials"
        not in response.headers
    )


def test_empty_allowlist_denies_permission(
    monkeypatch,
):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "",
    )

    test_app = FastAPI()

    configure_cors(test_app)

    @test_app.get("/resource")
    def get_resource():
        return {"status": "ok"}

    with TestClient(test_app) as test_client:
        response = test_client.get(
            "/resource",
            headers={
                "Origin": ALLOWED_ORIGIN,
            },
        )

        assert response.status_code == 200

        assert (
            "access-control-allow-origin"
            not in response.headers
        )

        options = preflight(
            test_client,
            ALLOWED_ORIGIN,
        )

        assert options.status_code == 400


def test_invalid_configuration_prevents_setup(
    monkeypatch,
):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "*",
    )

    test_app = FastAPI()

    with pytest.raises(RuntimeError):
        configure_cors(test_app)

    assert test_app.user_middleware == []


def test_unhandled_server_error_is_generic(
    cors_client,
):
    response = cors_client.get(
        "/failure",
        headers={
            "Origin": ALLOWED_ORIGIN,
        },
    )

    assert response.status_code == 500

    assert (
        "Synthetic server error"
        not in response.text
    )


def test_production_app_has_cors_middleware():
    middleware_names = [
        middleware.cls.__name__
        for middleware in app.user_middleware
    ]

    assert middleware_names.count(
        "CORSMiddleware"
    ) == 1


@pytest.mark.parametrize(
    "origin",
    [
        ALLOWED_ORIGIN,
        UNTRUSTED_ORIGIN,
    ],
)
def test_cors_does_not_bypass_authentication(
    client,
    origin,
):
    test_client, _ = client

    response = test_client.get(
        "/auth/me",
        headers={"Origin": origin},
    )

    assert response.status_code == 401

    assert (
        response.headers["www-authenticate"]
        == "Bearer"
    )

    assert response.json()["detail"] == (
        "Invalid or expired authentication credentials"
    )


def test_valid_bearer_token_with_origin(
    client,
):
    test_client, _ = client

    registration = test_client.post(
        "/auth/register",
        json={
            "full_name": "CORS Test Patient",
            "email": "corspatient@example.com",
            "password": "SecurePassword123!",
        },
    )

    assert registration.status_code == 201

    login = test_client.post(
        "/auth/login",
        data={
            "username": "corspatient@example.com",
            "password": "SecurePassword123!",
        },
    )

    assert login.status_code == 200

    token = login.json()["access_token"]

    response = test_client.get(
        "/auth/me",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 200

    assert response.json()["id"] == (
        registration.json()["id"]
    )

    assert (
        response.json()["email"]
        == "corspatient@example.com"
    )

    assert "password_hash" not in response.json()
