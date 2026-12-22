import pytest

from sqlalchemy import select

from app.core.rate_limit_config import (
    RateLimitOperation,
)
from app.models import AuthRateLimitBucket
from app.services.rate_limit_service import (
    consume_rate_limit,
    fingerprint_client,
    normalize_client_address,
    purge_expired_rate_limits,
)

from tests.test_auth_models import auth_db
from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine


LOGIN = RateLimitOperation.LOGIN

REGISTER = RateLimitOperation.REGISTER

ADDRESS = "192.0.2.10"

NOW = 1200


@pytest.fixture(autouse=True)
def rate_limit_configuration(monkeypatch):
    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN",
        "3",
    )

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_REGISTER",
        "3",
    )

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "synthetic-rate-limit-test-secret",
    )


@pytest.mark.parametrize(
    "address, expected",
    [
        ("192.0.2.10", "192.0.2.10"),
        ("::ffff:192.0.2.10", "192.0.2.10"),
        ("2001:db8::1", "2001:db8::/64"),
        ("2001:db8::2", "2001:db8::/64"),
        ("invalid", "unknown"),
        (None, "unknown"),
    ],
)
def test_normalize_address(
    address,
    expected,
):
    assert normalize_client_address(
        address
    ) == expected


def test_fingerprint_is_stable():
    first = fingerprint_client(ADDRESS)
    second = fingerprint_client(ADDRESS)

    assert first == second
    assert len(first) == 64
    assert ADDRESS not in first


def test_different_client_fingerprints():
    assert fingerprint_client(
        "192.0.2.10"
    ) != fingerprint_client(
        "192.0.2.11"
    )


def test_mapped_ipv6_shares_fingerprint():
    assert fingerprint_client(
        "192.0.2.10"
    ) == fingerprint_client(
        "::ffff:192.0.2.10"
    )


def test_ipv6_subnet_shares_fingerprint():
    assert fingerprint_client(
        "2001:db8::1"
    ) == fingerprint_client(
        "2001:db8::2"
    )


def test_first_request(auth_db):
    db, _ = auth_db

    result = consume_rate_limit(
        db,
        LOGIN,
        ADDRESS,
        now=NOW,
    )

    assert result.allowed is True
    assert result.remaining == 2
    assert result.retry_after == 0


def test_limit_boundary(auth_db):
    db, _ = auth_db

    for remaining in (2, 1, 0):
        result = consume_rate_limit(
            db,
            LOGIN,
            ADDRESS,
            now=NOW,
        )

        assert result.allowed is True
        assert result.remaining == remaining

    blocked = consume_rate_limit(
        db,
        LOGIN,
        ADDRESS,
        now=NOW,
    )

    assert blocked.allowed is False
    assert blocked.remaining == 0
    assert blocked.retry_after == 60


def test_rejected_requests_do_not_increment(
    auth_db,
):
    db, _ = auth_db

    for _ in range(10):
        consume_rate_limit(
            db,
            LOGIN,
            ADDRESS,
            now=NOW,
        )

    bucket = db.scalar(
        select(AuthRateLimitBucket).where(
            AuthRateLimitBucket.operation
            == LOGIN.value,

            AuthRateLimitBucket.client_key
            == fingerprint_client(ADDRESS),

            AuthRateLimitBucket.window_start
            == NOW,
        )
    )

    assert bucket.request_count == 3


def test_limit_resets_next_window(auth_db):
    db, _ = auth_db

    for _ in range(3):
        consume_rate_limit(
            db,
            LOGIN,
            ADDRESS,
            now=NOW,
        )

    blocked = consume_rate_limit(
        db,
        LOGIN,
        ADDRESS,
        now=NOW + 59,
    )

    assert blocked.allowed is False
    assert blocked.retry_after == 1

    allowed = consume_rate_limit(
        db,
        LOGIN,
        ADDRESS,
        now=NOW + 60,
    )

    assert allowed.allowed is True
    assert allowed.remaining == 2


def test_independent_clients(auth_db):
    db, _ = auth_db

    for _ in range(3):
        consume_rate_limit(
            db,
            LOGIN,
            ADDRESS,
            now=NOW,
        )

    result = consume_rate_limit(
        db,
        LOGIN,
        "192.0.2.11",
        now=NOW,
    )

    assert result.allowed is True
    assert result.remaining == 2


def test_independent_operations(auth_db):
    db, _ = auth_db

    for _ in range(3):
        consume_rate_limit(
            db,
            LOGIN,
            ADDRESS,
            now=NOW,
        )

    result = consume_rate_limit(
        db,
        REGISTER,
        ADDRESS,
        now=NOW,
    )

    assert result.allowed is True
    assert result.remaining == 2


def test_cleanup_preserves_current_window(
    auth_db,
):
    db, _ = auth_db

    consume_rate_limit(
        db,
        LOGIN,
        ADDRESS,
        now=NOW,
    )

    consume_rate_limit(
        db,
        LOGIN,
        ADDRESS,
        now=NOW + 60,
    )

    purge_expired_rate_limits(
        db,
        now=NOW + 60,
    )

    buckets = db.scalars(
        select(AuthRateLimitBucket).where(
            AuthRateLimitBucket.operation
            == LOGIN.value,

            AuthRateLimitBucket.client_key
            == fingerprint_client(ADDRESS),
        )
    ).all()

    assert len(buckets) == 1

    assert buckets[0].window_start == (
        NOW + 60
    )

    assert buckets[0].request_count == 1


def test_rate_limit_persists_after_rollback(
    auth_db,
):
    db, _ = auth_db

    consume_rate_limit(
        db,
        LOGIN,
        ADDRESS,
        now=NOW,
    )

    db.rollback()

    result = consume_rate_limit(
        db,
        LOGIN,
        ADDRESS,
        now=NOW,
    )

    assert result.allowed is True
    assert result.remaining == 1