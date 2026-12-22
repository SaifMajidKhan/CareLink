import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.core import rate_limit_route
from app.core.rate_limit_config import (
    RateLimitOperation,
)
from app.services.rate_limit_service import (
    consume_rate_limit,
)

from tests.test_registration import client


ENDPOINTS = [
    ("POST", "/auth/login"),
    ("POST", "/auth/register"),
    ("POST", "/auth/register/caregiver"),
    ("POST", "/auth/refresh"),
    ("GET", "/auth/providers"),
    ("POST", "/auth/social/google/start"),
    ("POST", "/auth/social/facebook/start"),
    ("GET", "/auth/social/google/callback"),
    ("GET", "/auth/social/facebook/callback"),
    ("POST", "/auth/social/exchange"),
    ("POST", "/auth/social/google/native"),
    ("POST", "/auth/social/facebook/native"),
]


@pytest.fixture(autouse=True)
def rate_clock(
    monkeypatch,
    isolated_auth_rate_limit_database,
):
    for operation in RateLimitOperation:
        monkeypatch.setenv(
            (
                "AUTH_RATE_LIMIT_"
                + operation.value.upper()
            ),
            "2",
        )

    clock = [1200]

    def consume(db, operation, address):
        return consume_rate_limit(
            db,
            operation,
            address,
            now=clock[0],
        )

    monkeypatch.setattr(
        rate_limit_route,
        "consume_rate_limit",
        consume,
    )

    return clock


def request_endpoint(
    test_client,
    method,
    path,
):
    if method == "GET":
        return test_client.get(path)

    return test_client.post(
        path,
        json={},
    )


def assert_rate_limited(response):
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

    assert response.headers[
        "Pragma"
    ] == "no-cache"

    assert response.headers[
        "Referrer-Policy"
    ] == "no-referrer"


@pytest.mark.parametrize(
    "method,path",
    ENDPOINTS,
)
def test_endpoint_rate_limit(
    client,
    method,
    path,
):
    test_client, _ = client

    for _ in range(2):
        response = request_endpoint(
            test_client,
            method,
            path,
        )

        assert response.status_code not in (
            429,
            503,
        )

    blocked = request_endpoint(
        test_client,
        method,
        path,
    )

    assert_rate_limited(blocked)


@pytest.mark.parametrize(
    "method,first,second",
    [
        (
            "POST",
            "/auth/register",
            "/auth/register/caregiver",
        ),
        (
            "POST",
            "/auth/social/google/native",
            "/auth/social/facebook/native",
        ),
        (
            "POST",
            "/auth/social/google/start",
            "/auth/social/facebook/start",
        ),
        (
            "GET",
            "/auth/social/google/callback",
            "/auth/social/facebook/callback",
        ),
    ],
)
def test_shared_rate_limit(
    client,
    method,
    first,
    second,
):
    test_client, _ = client

    for path in (first, second):
        response = request_endpoint(
            test_client,
            method,
            path,
        )

        assert response.status_code not in (
            429,
            503,
        )

    response = request_endpoint(
        test_client,
        method,
        second,
    )

    assert_rate_limited(response)


def test_login_formats_share_limit(client):
    test_client, _ = client

    first = test_client.post(
        "/auth/login",
        json={
            "email": "missing@example.com",
            "password": "SyntheticPassword123!",
        },
    )

    assert first.status_code == 401

    second = test_client.post(
        "/auth/login",
        data={
            "username": "missing@example.com",
            "password": "SyntheticPassword123!",
        },
    )

    assert second.status_code == 401

    blocked = test_client.post(
        "/auth/login",
        json={
            "email": "missing@example.com",
            "password": "SyntheticPassword123!",
        },
    )

    assert_rate_limited(blocked)


def test_registration_counts_conflicts(client):
    test_client, _ = client

    payload = {
        "full_name": "Synthetic Patient",
        "email": "rate-limit@example.com",
        "password": "SyntheticPassword123!",
    }

    first = test_client.post(
        "/auth/register",
        json=payload,
    )

    assert first.status_code == 201

    second = test_client.post(
        "/auth/register",
        json=payload,
    )

    assert second.status_code == 409

    blocked = test_client.post(
        "/auth/register",
        json=payload,
    )

    assert_rate_limited(blocked)


def test_malformed_json_counts(client):
    test_client, _ = client

    for _ in range(2):
        response = test_client.post(
            "/auth/register",
            content="{",
            headers={
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 422

    blocked = test_client.post(
        "/auth/register",
        content="{",
        headers={
            "Content-Type": "application/json",
        },
    )

    assert_rate_limited(blocked)


def test_forwarded_headers_do_not_bypass(
    client,
):
    test_client, _ = client

    for address in (
        "192.0.2.10",
        "192.0.2.11",
    ):
        response = test_client.get(
            "/auth/providers",
            headers={
                "X-Forwarded-For": address,
                "X-Real-IP": address,
            },
        )

        assert response.status_code == 200

    blocked = test_client.get(
        "/auth/providers",
        headers={
            "X-Forwarded-For": "192.0.2.12",
            "X-Real-IP": "192.0.2.12",
        },
    )

    assert_rate_limited(blocked)


def test_different_client_addresses(client):
    with TestClient(
        app,
        client=("192.0.2.10", 50000),
    ) as first:

        for _ in range(2):
            assert first.get(
                "/auth/providers"
            ).status_code == 200

        assert_rate_limited(
            first.get("/auth/providers")
        )

    with TestClient(
        app,
        client=("192.0.2.11", 50000),
    ) as second:

        assert second.get(
            "/auth/providers"
        ).status_code == 200


def test_rate_limit_window_reset(
    client,
    rate_clock,
):
    test_client, _ = client

    for _ in range(2):
        assert test_client.get(
            "/auth/providers"
        ).status_code == 200

    assert_rate_limited(
        test_client.get("/auth/providers")
    )

    rate_clock[0] += 59

    blocked = test_client.get(
        "/auth/providers"
    )

    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "1"

    rate_clock[0] += 1

    assert test_client.get(
        "/auth/providers"
    ).status_code == 200


def test_database_failure_is_fail_closed(
    client,
    monkeypatch,
    caplog,
):
    test_client, _ = client

    secret = "PRIVATE_DATABASE_TEST_MARKER"

    def unavailable():
        raise RuntimeError(secret)

    monkeypatch.setattr(
        rate_limit_route,
        "SessionLocal",
        unavailable,
    )

    response = test_client.post(
        "/auth/login",
        json={},
    )

    assert response.status_code == 503

    assert response.json() == {
        "detail": (
            "Authentication temporarily unavailable"
        ),
    }

    assert response.headers[
        "Cache-Control"
    ] == "no-store"

    assert secret not in response.text
    assert secret not in caplog.text


def test_unlimited_endpoints(client):
    test_client, _ = client

    for _ in range(4):
        assert test_client.get(
            "/health"
        ).status_code == 200

        assert test_client.get(
            "/me"
        ).status_code == 401

        assert test_client.get(
            "/auth/me"
        ).status_code == 401

        assert test_client.post(
            "/auth/logout"
        ).status_code == 401


def test_openapi_rate_limit_contract():
    schema = app.openapi()

    operations = (
        rate_limit_route.RATE_LIMITED_OPERATIONS
    )

    assert len(operations) == 10

    for method, path in operations:
        responses = schema["paths"][path][
            method.lower()
        ]["responses"]

        assert "429" in responses
        assert "503" in responses

        assert "Retry-After" in (
            responses["429"]["headers"]
        )

    for method, path in (
        ("get", "/me"),
        ("get", "/auth/me"),
        ("post", "/auth/logout"),
        ("get", "/health"),
    ):
        responses = schema["paths"][path][
            method
        ]["responses"]

        assert "429" not in responses