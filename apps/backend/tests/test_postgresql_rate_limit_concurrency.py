from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.rate_limit_config import (
    RateLimitOperation,
)
from app.models import AuthRateLimitBucket
from app.services.rate_limit_service import (
    consume_rate_limit,
    fingerprint_client,
)
from app.services.rate_limit_maintenance import (
    CLEANUP_LOCK_SQL,
    cleanup_expired_buckets,
)

from tests.test_postgresql_integration import pg_engine


pytestmark = pytest.mark.postgresql


LOGIN = RateLimitOperation.LOGIN
REGISTER = RateLimitOperation.REGISTER

ADDRESS_A = "192.0.2.10"
ADDRESS_B = "192.0.2.11"

NOW = 1200


@pytest.fixture
def concurrent_limit_db(
    pg_engine,
    monkeypatch,
    isolated_auth_rate_limit_database,
):
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "synthetic-concurrency-" + uuid4().hex,
    )

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN",
        "3",
    )

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_REGISTER",
        "3",
    )

    keys = [
        fingerprint_client(ADDRESS_A),
        fingerprint_client(ADDRESS_B),
    ]

    try:
        yield pg_engine

    finally:
        with pg_engine.begin() as connection:
            connection.execute(
                delete(AuthRateLimitBucket).where(
                    AuthRateLimitBucket.client_key.in_(
                        keys
                    )
                )
            )


def run_simultaneous(engine, jobs):
    barrier = Barrier(len(jobs))

    def worker(job):
        operation, address, now = job

        barrier.wait(timeout=15)

        with Session(engine) as db:
            db.execute(
                text(
                    "SET LOCAL statement_timeout = '15s'"
                )
            )

            return consume_rate_limit(
                db,
                operation,
                address,
                now=now,
            )

    with ThreadPoolExecutor(
        max_workers=len(jobs)
    ) as executor:
        return list(
            executor.map(
                worker,
                jobs,
                timeout=40,
            )
        )


def stored_count(
    engine,
    operation,
    address,
    window,
):
    with Session(engine) as db:
        return db.scalar(
            select(
                AuthRateLimitBucket.request_count
            ).where(
                AuthRateLimitBucket.operation
                == operation.value,

                AuthRateLimitBucket.client_key
                == fingerprint_client(address),

                AuthRateLimitBucket.window_start
                == window,
            )
        )


def assert_results(results, limit):
    allowed = [
        result
        for result in results
        if result.allowed
    ]

    blocked = [
        result
        for result in results
        if not result.allowed
    ]

    assert len(allowed) == limit

    assert len(blocked) == (
        len(results) - limit
    )

    assert sorted(
        result.remaining
        for result in allowed
    ) == list(range(limit))

    assert all(
        result.remaining == 0
        and result.retry_after == 60
        for result in blocked
    )


@pytest.mark.parametrize(
    "attempts,limit",
    [
        (8, 1),
        (8, 3),
        (12, 5),
    ],
)
def test_concurrent_requests_respect_limit(
    concurrent_limit_db,
    monkeypatch,
    attempts,
    limit,
):
    engine = concurrent_limit_db

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN",
        str(limit),
    )

    results = run_simultaneous(
        engine,
        [
            (LOGIN, ADDRESS_A, NOW)
            for _ in range(attempts)
        ],
    )

    assert_results(results, limit)

    assert stored_count(
        engine,
        LOGIN,
        ADDRESS_A,
        NOW,
    ) == limit


@pytest.mark.parametrize(
    "second_operation,second_address",
    [
        (LOGIN, ADDRESS_B),
        (REGISTER, ADDRESS_A),
    ],
)
def test_independent_concurrent_buckets(
    concurrent_limit_db,
    second_operation,
    second_address,
):
    engine = concurrent_limit_db

    jobs = (
        [(LOGIN, ADDRESS_A, NOW)] * 6
        + [
            (
                second_operation,
                second_address,
                NOW,
            )
        ] * 6
    )

    results = run_simultaneous(
        engine,
        jobs,
    )

    assert_results(results[:6], 3)
    assert_results(results[6:], 3)

    assert stored_count(
        engine,
        LOGIN,
        ADDRESS_A,
        NOW,
    ) == 3

    assert stored_count(
        engine,
        second_operation,
        second_address,
        NOW,
    ) == 3


def test_concurrent_new_window(
    concurrent_limit_db,
):
    engine = concurrent_limit_db

    with Session(engine) as db:
        for _ in range(3):
            result = consume_rate_limit(
                db,
                LOGIN,
                ADDRESS_A,
                now=NOW,
            )

            assert result.allowed

    results = run_simultaneous(
        engine,
        [
            (LOGIN, ADDRESS_A, NOW + 60)
            for _ in range(8)
        ],
    )

    assert_results(results, 3)

    assert stored_count(
        engine,
        LOGIN,
        ADDRESS_A,
        NOW,
    ) == 3

    assert stored_count(
        engine,
        LOGIN,
        ADDRESS_A,
        NOW + 60,
    ) == 3


def test_cleanup_skips_held_advisory_lock(
    pg_engine,
):
    with Session(pg_engine) as first:
        assert first.scalar(
            text(CLEANUP_LOCK_SQL)
        ) is True

        with Session(pg_engine) as second:
            result = cleanup_expired_buckets(
                second,
                now=NOW,
            )

            assert result is None

        first.rollback()

def test_concurrent_account_login_limit(
    pg_engine,
    monkeypatch,
    isolated_auth_rate_limit_database,
):
    from app.services.rate_limit_service import (
        consume_login_account_rate_limit,
        fingerprint_login_account,
    )

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "synthetic-account-concurrency-" + uuid4().hex,
    )

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN_ACCOUNT",
        "3",
    )

    email = "concurrent@example.com"

    key = fingerprint_login_account(email)

    barrier = Barrier(8)

    def worker(_):
        barrier.wait(timeout=15)

        with Session(pg_engine) as db:
            db.execute(
                text(
                    "SET LOCAL statement_timeout = '15s'"
                )
            )

            return consume_login_account_rate_limit(
                db,
                email,
                now=NOW,
            )

    try:
        with ThreadPoolExecutor(
            max_workers=8
        ) as executor:
            results = list(
                executor.map(
                    worker,
                    range(8),
                    timeout=40,
                )
            )

        assert_results(results, 3)

        with Session(pg_engine) as db:
            count = db.scalar(
                select(
                    AuthRateLimitBucket.request_count
                ).where(
                    AuthRateLimitBucket.operation
                    == LOGIN.value,

                    AuthRateLimitBucket.client_key
                    == key,

                    AuthRateLimitBucket.window_start
                    == NOW,
                )
            )

            assert count == 3

    finally:
        with pg_engine.begin() as connection:
            connection.execute(
                delete(AuthRateLimitBucket).where(
                    AuthRateLimitBucket.client_key
                    == key
                )
            )