import asyncio

from uuid import uuid4

from sqlalchemy import select
from fastapi.testclient import TestClient

from app.main import app
from app.models import AuthRateLimitBucket
from app.core.rate_limit_config import (
    RateLimitOperation,
)
from app.services import rate_limit_maintenance
from app.services.rate_limit_service import (
    consume_rate_limit,
    fingerprint_client,
)

from tests.test_auth_models import auth_db
from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine


LOGIN = RateLimitOperation.LOGIN

ADDRESS = "192.0.2.50"

NOW = 1200


def test_cleanup_retention(
    auth_db,
    monkeypatch,
):
    db, _ = auth_db

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN",
        "3",
    )

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "synthetic-maintenance-" + uuid4().hex,
    )

    for window in (
        NOW,
        NOW + 60,
        NOW + 120,
        NOW + 180,
    ):
        result = consume_rate_limit(
            db,
            LOGIN,
            ADDRESS,
            now=window,
        )

        assert result.allowed

    deleted = (
        rate_limit_maintenance.cleanup_expired_buckets(
            db,
            now=NOW + 180,
        )
    )

    assert deleted is not None
    assert deleted >= 1

    windows = db.scalars(
        select(
            AuthRateLimitBucket.window_start
        ).where(
            AuthRateLimitBucket.operation
            == LOGIN.value,

            AuthRateLimitBucket.client_key
            == fingerprint_client(ADDRESS),
        ).order_by(
            AuthRateLimitBucket.window_start
        )
    ).all()

    assert windows == [
        NOW + 60,
        NOW + 120,
        NOW + 180,
    ]


def test_cleanup_loop_recovers_from_failure(
    monkeypatch,
    caplog,
):
    calls = []

    secret = "PRIVATE_MAINTENANCE_ERROR_MARKER"

    async def scenario():
        stop = asyncio.Event()

        loop = asyncio.get_running_loop()

        def cleanup():
            calls.append(True)

            if len(calls) == 1:
                raise RuntimeError(secret)

            loop.call_soon_threadsafe(
                stop.set
            )

        monkeypatch.setattr(
            rate_limit_maintenance,
            "cleanup_once",
            cleanup,
        )

        await asyncio.wait_for(
            rate_limit_maintenance.run_cleanup_loop(
                stop,
                interval_seconds=0.01,
            ),
            timeout=5,
        )

    asyncio.run(scenario())

    assert len(calls) == 2

    assert (
        "Authentication rate limit cleanup failed"
        in caplog.text
    )

    assert secret not in caplog.text


def test_application_cleanup_lifecycle(
    monkeypatch,
):
    events = []

    async def fake_cleanup_loop(stop):
        events.append("started")

        await stop.wait()

        events.append("stopped")

    monkeypatch.setattr(
        rate_limit_maintenance,
        "run_cleanup_loop",
        fake_cleanup_loop,
    )

    with TestClient(app) as test_client:
        response = test_client.get(
            "/health"
        )

        assert response.status_code == 200

    assert events == [
        "started",
        "stopped",
    ]