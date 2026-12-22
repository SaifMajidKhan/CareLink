import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app
from app.api.social_auth import router as social_router
from app.core import rate_limit_route
from app.core.cors import configure_cors
from app.core.rate_limit_config import (
    get_login_account_rate_limit,
)
from app.services.rate_limit_service import (
    consume_rate_limit,
    consume_login_account_rate_limit,
    fingerprint_client,
    fingerprint_login_account,
)

from tests.test_registration import client


ACCOUNT = "rate-limit@example.com"

PASSWORD = "SyntheticPassword123!"

NOW = 1200


@pytest.fixture(autouse=True)
def account_limit_configuration(
    monkeypatch,
    isolated_auth_rate_limit_database,
):
    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN_ACCOUNT",
        "2",
    )

    def consume_ip(db, operation, address):
        return consume_rate_limit(
            db,
            operation,
            address,
            now=NOW,
        )

    def consume_account(db, email):
        return consume_login_account_rate_limit(
            db,
            email,
            now=NOW,
        )

    monkeypatch.setattr(
        rate_limit_route,
        "consume_rate_limit",
        consume_ip,
    )

    monkeypatch.setattr(
        rate_limit_route,
        "consume_login_account_rate_limit",
        consume_account,
    )


def login_attempt(
    email,
    address,
    *,
    form=False,
    password=PASSWORD,
):
    with TestClient(
        app,
        client=(address, 50000),
    ) as test_client:

        if form:
            return test_client.post(
                "/auth/login",
                data={
                    "username": email,
                    "password": password,
                },
            )

        return test_client.post(
            "/auth/login",
            json={
                "email": email,
                "password": password,
            },
        )


def assert_blocked(response):
    assert response.status_code == 429

    assert response.json() == {
        "detail": "Too many requests",
    }

    assert response.headers[
        "Retry-After"
    ] == "60"

    assert response.headers[
        "Cache-Control"
    ] == "no-store"


def test_default_account_limit(monkeypatch):
    monkeypatch.delenv(
        "AUTH_RATE_LIMIT_LOGIN_ACCOUNT",
        raising=False,
    )

    assert get_login_account_rate_limit() == 20


@pytest.mark.parametrize(
    "value",
    ["0", "-1", "10001", "invalid", ""],
)
def test_invalid_account_limit(
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN_ACCOUNT",
        value,
    )

    with pytest.raises(RuntimeError):
        get_login_account_rate_limit()


def test_account_fingerprint_normalization():
    first = fingerprint_login_account(
        ACCOUNT
    )

    second = fingerprint_login_account(
        "  RATE-LIMIT@EXAMPLE.COM  "
    )

    assert first == second

    assert len(first) == 64

    assert ACCOUNT not in first


def test_fingerprint_namespaces_are_separate():
    value = "192.0.2.10"

    assert fingerprint_client(
        value
    ) != fingerprint_login_account(
        value
    )


def test_same_account_across_different_ips(client):
    first = login_attempt(
        ACCOUNT,
        "192.0.2.10",
    )

    assert first.status_code == 401

    second = login_attempt(
        "RATE-LIMIT@EXAMPLE.COM",
        "192.0.2.11",
        form=True,
    )

    assert second.status_code == 401

    blocked = login_attempt(
        ACCOUNT,
        "192.0.2.12",
    )

    assert_blocked(blocked)


def test_different_accounts_are_independent(client):
    for _ in range(2):
        response = login_attempt(
            ACCOUNT,
            "192.0.2.10",
        )

        assert response.status_code == 401

    assert_blocked(
        login_attempt(
            ACCOUNT,
            "192.0.2.11",
        )
    )

    response = login_attempt(
        "another@example.com",
        "192.0.2.10",
    )

    assert response.status_code == 401


def test_ip_limit_remains_enforced(
    client,
    monkeypatch,
):
    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN",
        "2",
    )

    for email in (
        "first@example.com",
        "second@example.com",
    ):
        response = login_attempt(
            email,
            "192.0.2.10",
        )

        assert response.status_code == 401

    blocked = login_attempt(
        "third@example.com",
        "192.0.2.10",
    )

    assert_blocked(blocked)


def test_successful_logins_count(client):
    test_client, _ = client

    registration = test_client.post(
        "/auth/register",
        json={
            "full_name": "Synthetic Patient",
            "email": ACCOUNT,
            "password": PASSWORD,
        },
    )

    assert registration.status_code == 201

    for address in (
        "192.0.2.10",
        "192.0.2.11",
    ):
        response = login_attempt(
            ACCOUNT,
            address,
        )

        assert response.status_code == 200

    blocked = login_attempt(
        ACCOUNT,
        "192.0.2.12",
    )

    assert_blocked(blocked)


def test_existing_and_missing_accounts_match(client):
    test_client, _ = client

    registration = test_client.post(
        "/auth/register",
        json={
            "full_name": "Synthetic Patient",
            "email": ACCOUNT,
            "password": PASSWORD,
        },
    )

    assert registration.status_code == 201

    for address in (
        "192.0.2.10",
        "192.0.2.11",
        "192.0.2.12",
    ):
        existing = login_attempt(
            ACCOUNT,
            address,
            password="IncorrectPassword123!",
        )

        missing = login_attempt(
            "missing@example.com",
            address,
            password="IncorrectPassword123!",
        )

        assert existing.status_code == (
            missing.status_code
        )

        assert existing.json() == missing.json()

    assert_blocked(existing)
    assert_blocked(missing)


def test_account_limiter_failure_is_fail_closed(
    client,
    monkeypatch,
    caplog,
):
    marker = "PRIVATE_ACCOUNT_LIMIT_ERROR"

    def unavailable(db, email):
        raise RuntimeError(marker)

    monkeypatch.setattr(
        rate_limit_route,
        "consume_login_account_rate_limit",
        unavailable,
    )

    response = login_attempt(
        ACCOUNT,
        "192.0.2.10",
    )

    assert response.status_code == 503

    assert response.json() == {
        "detail": (
            "Authentication temporarily unavailable"
        ),
    }

    assert marker not in response.text
    assert marker not in caplog.text


def test_cors_exposes_retry_after(monkeypatch):
    origin = "https://frontend.example"

    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        origin,
    )

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_PROVIDERS",
        "1",
    )

    test_app = FastAPI()

    configure_cors(test_app)

    test_app.include_router(social_router)

    with TestClient(test_app) as test_client:
        first = test_client.get(
            "/auth/providers",
            headers={"Origin": origin},
        )

        assert first.status_code == 200

        blocked = test_client.get(
            "/auth/providers",
            headers={"Origin": origin},
        )

        assert_blocked(blocked)

        assert blocked.headers[
            "Access-Control-Allow-Origin"
        ] == origin

        exposed = blocked.headers[
            "Access-Control-Expose-Headers"
        ].lower()

        assert "retry-after" in exposed

        rejected = test_client.get(
            "/auth/providers",
            headers={
                "Origin": "https://untrusted.example",
            },
        )

        assert (
            "Access-Control-Allow-Origin"
            not in rejected.headers
        )