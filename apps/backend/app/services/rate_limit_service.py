import hashlib
import hmac
import ipaddress
import time
from uuid import UUID

from dataclasses import dataclass

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import (
    insert as postgresql_insert,
)
from sqlalchemy.dialects.sqlite import (
    insert as sqlite_insert,
)
from sqlalchemy.orm import Session

from app.core.rate_limit_config import (
    RATE_LIMIT_WINDOW_SECONDS,
    RateLimitOperation,
    get_rate_limit,
    get_rate_limit_secret,
    get_login_account_rate_limit,
)
from app.models import AuthRateLimitBucket


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    remaining: int
    retry_after: int


def normalize_client_address(
    client_address: str | None,
) -> str:
    if not client_address:
        return "unknown"

    try:
        address = ipaddress.ip_address(client_address)

    except ValueError:
        return "unknown"

    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)

        network = ipaddress.ip_network(
            f"{address}/64",
            strict=False,
        )

        return str(network)

    return str(address)


def fingerprint_client(
    client_address: str | None,
) -> str:
    normalized = normalize_client_address(
        client_address
    )

    message = (
        "carelink/auth-rate-limit/v1:"
        + normalized
    ).encode("utf-8")

    return hmac.new(
        get_rate_limit_secret(),
        message,
        hashlib.sha256,
    ).hexdigest()

def fingerprint_login_account(
    email: str,
) -> str:
    normalized = email.strip().lower()

    message = (
        "carelink/auth-rate-limit/account/v1:"
        + normalized
    ).encode("utf-8")

    return hmac.new(
        get_rate_limit_secret(),
        message,
        hashlib.sha256,
    ).hexdigest()

def fingerprint_connection_actor(
    actor_id: UUID,
) -> str:
    normalized = str(actor_id)

    message = (
        "carelink/connection-rate-limit/account/v1:"
        + normalized
    ).encode("utf-8")

    return hmac.new(
        get_rate_limit_secret(),
        message,
        hashlib.sha256,
    ).hexdigest()

def consume_rate_limit(
    db: Session,
    operation: RateLimitOperation,
    client_address: str | None,
    *,
    now: int | None = None,
    login_email: str | None = None,
    actor_id: UUID | None = None,
) -> RateLimitDecision:
    """
    Atomically consume one request allowance.

    Use a dedicated database session, separate from
    the authentication transaction.
    """

    operation = RateLimitOperation(operation)

    if operation == RateLimitOperation.CONNECTION_REQUEST:
        if (
            actor_id is None
            or client_address is not None
            or login_email is not None
        ):
            raise ValueError(
                "Invalid connection rate limit operation"
            )

        limit = get_rate_limit(operation)
        client_key = fingerprint_connection_actor(actor_id)

    elif actor_id is not None:
        raise ValueError(
            "Unexpected rate limit account identifier"
        )

    elif login_email is not None:
        if (
            operation != RateLimitOperation.LOGIN
            or client_address is not None
        ):
            raise ValueError(
            "Invalid account rate limit operation"
            )

        limit = get_login_account_rate_limit()

        client_key = fingerprint_login_account(
            login_email
        )

    else:
        limit = get_rate_limit(operation)

        client_key = fingerprint_client(
            client_address
        )

    current_time = (
        int(time.time())
        if now is None
        else now
    )

    if current_time < 0:
        raise ValueError("Invalid rate limit time")

    window_start = (
        current_time
        // RATE_LIMIT_WINDOW_SECONDS
        * RATE_LIMIT_WINDOW_SECONDS
    )

    window_end = (
        window_start + RATE_LIMIT_WINDOW_SECONDS
    )

    table = AuthRateLimitBucket.__table__

    dialect = db.get_bind().dialect.name

    if dialect == "postgresql":
        insert = postgresql_insert

    elif dialect == "sqlite":
        insert = sqlite_insert

    else:
        raise RuntimeError(
            "Unsupported rate limit database"
        )

    statement = insert(table).values(
        operation=operation.value,
        client_key=client_key,
        window_start=window_start,
        expires_at=window_end,
        request_count=1,
    )

    statement = statement.on_conflict_do_update(
        index_elements=[
            table.c.operation,
            table.c.client_key,
            table.c.window_start,
        ],
        set_={
            "request_count": (
                table.c.request_count + 1
            ),
        },
        where=table.c.request_count < limit,
    ).returning(
        table.c.request_count
    )

    try:
        count = db.execute(
            statement
        ).scalar_one_or_none()

        db.commit()

    except Exception:
        db.rollback()
        raise

    if count is None:
        return RateLimitDecision(
            allowed=False,
            remaining=0,
            retry_after=window_end - current_time,
        )

    return RateLimitDecision(
        allowed=True,
        remaining=max(0, limit - count),
        retry_after=0,
    )

def consume_login_account_rate_limit(
    db: Session,
    email: str,
    *,
    now: int | None = None,
) -> RateLimitDecision:
    return consume_rate_limit(
        db,
        RateLimitOperation.LOGIN,
        None,
        now=now,
        login_email=email,
    )

def consume_connection_request_rate_limit(
    db: Session,
    actor_id: UUID,
    *,
    now: int | None = None,
) -> RateLimitDecision:
    return consume_rate_limit(
        db,
        RateLimitOperation.CONNECTION_REQUEST,
        None,
        now=now,
        actor_id=actor_id,
    )

def purge_expired_rate_limits(
    db: Session,
    *,
    now: int | None = None,
) -> int:
    """Remove expired rate limit buckets."""

    current_time = (
        int(time.time())
        if now is None
        else now
    )

    try:
        result = db.execute(
            delete(AuthRateLimitBucket).where(
                AuthRateLimitBucket.expires_at
                <= current_time
            )
        )

        deleted = result.rowcount

        db.commit()

        return deleted

    except Exception:
        db.rollback()
        raise