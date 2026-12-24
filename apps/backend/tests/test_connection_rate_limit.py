from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.core import rate_limit_route

from app.models import AuthRateLimitBucket

from app.services.rate_limit_service import (
    consume_connection_request_rate_limit,
    fingerprint_connection_actor,
)

from tests.test_registration import client
from tests.test_caregiver_api import register_caregiver

from tests.test_connection_api import (
    accounts,
    decide,
    request_connection,
)


NOW = 1200


@pytest.fixture(autouse=True)
def configure_connection_limit(
    monkeypatch,
    isolated_auth_rate_limit_database,
):
    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_CONNECTION_REQUEST",
        "2",
    )

    def consume(db, actor_id):
        return consume_connection_request_rate_limit(
            db,
            actor_id,
            now=NOW,
        )

    monkeypatch.setattr(
        rate_limit_route,
        "consume_connection_request_rate_limit",
        consume,
    )


def assert_blocked(response):
    assert response.status_code == 429
    assert response.json() == {
        "detail": "Too many requests"
    }

    assert response.headers["Retry-After"] == "60"
    assert response.headers["Cache-Control"] == "no-store"


def test_connection_requests_are_rate_limited(accounts):
    test_client, _, patient, caregiver = accounts

    first = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert first.status_code == 201

    duplicate = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert duplicate.status_code == 409

    blocked = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert_blocked(blocked)


def test_legacy_invitation_limit(accounts):
    test_client, _, patient, caregiver = accounts

    def invite():
        return test_client.post(
            "/caregivers",
            json={
                "caregiver_email": (
                    "connection-caregiver@example.com"
                )
            },
            headers=patient["headers"],
        )

    assert invite().status_code == 201
    assert invite().status_code == 409

    assert_blocked(invite())


def test_connection_allowances_are_account_specific(accounts):
    test_client, _, patient, caregiver = accounts

    for expected in (201, 409):
        response = request_connection(
            test_client,
            patient,
            caregiver,
        )

        assert response.status_code == expected

    assert_blocked(
        request_connection(
            test_client,
            patient,
            caregiver,
        )
    )

    other = register_caregiver(
        test_client,
        "independent-caregiver@example.com",
    )

    assert request_connection(
        test_client,
        patient,
        other,
    ).status_code == 201


def test_unknown_patient_attempts_count(accounts):
    test_client, _, patient, caregiver = accounts

    for _ in range(2):
        response = request_connection(
            test_client,
            patient,
            caregiver,
            patient_id=str(uuid4()),
        )

        assert response.status_code == 404

    assert_blocked(
        request_connection(
            test_client,
            patient,
            caregiver,
        )
    )


def test_rate_limit_identity_is_fingerprinted(accounts):
    test_client, _, patient, caregiver = accounts

    assert request_connection(
        test_client,
        patient,
        caregiver,
    ).status_code == 201

    with rate_limit_route.SessionLocal() as db:
        bucket = db.scalar(
            select(AuthRateLimitBucket).where(
                AuthRateLimitBucket.operation
                == "connection_request"
            )
        )

        assert bucket is not None

        expected = fingerprint_connection_actor(
            UUID(caregiver["id"])
        )

        assert bucket.client_key == expected
        assert len(bucket.client_key) == 64

        assert caregiver["id"] not in bucket.client_key


def test_revocation_remains_available_when_limited(accounts):
    test_client, _, patient, caregiver = accounts

    created = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert created.status_code == 201

    connection_id = created.json()["id"]

    assert decide(
        test_client,
        patient,
        connection_id,
        "accept",
    ).status_code == 200

    assert request_connection(
        test_client,
        patient,
        caregiver,
    ).status_code == 409

    assert_blocked(
        request_connection(
            test_client,
            patient,
            caregiver,
        )
    )

    response = decide(
        test_client,
        caregiver,
        connection_id,
        "leave",
    )

    assert response.status_code == 200
    assert response.json() == {"state": "removed"}


def test_connection_limiter_fails_closed(
    accounts,
    monkeypatch,
):
    test_client, _, patient, caregiver = accounts

    def unavailable(db, actor_id):
        raise RuntimeError(
            "PRIVATE_RATE_LIMIT_FAILURE"
        )

    monkeypatch.setattr(
        rate_limit_route,
        "consume_connection_request_rate_limit",
        unavailable,
    )

    response = request_connection(
        test_client,
        patient,
        caregiver,
    )

    assert response.status_code == 503

    assert response.json() == {
        "detail": (
            "Connection requests temporarily unavailable"
        )
    }

    assert "PRIVATE_RATE_LIMIT_FAILURE" not in response.text

    response = test_client.get(
        "/connections",
        headers=patient["headers"],
    )

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "path",
    [
        "/connections",
        "/caregivers",
    ],
)
def test_connection_rate_limit_openapi(path):
    from app.main import app

    responses = app.openapi()["paths"][
        path
    ]["post"]["responses"]

    assert "429" in responses
    assert "503" in responses

    assert "Retry-After" in responses["429"]["headers"]