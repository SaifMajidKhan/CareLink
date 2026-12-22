import asyncio
import logging
import time

from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.database import SessionLocal
from app.services.rate_limit_service import (
    purge_expired_rate_limits,
)


logger = logging.getLogger(__name__)


CLEANUP_INTERVAL_SECONDS = 300

CLEANUP_GRACE_SECONDS = 120

CLEANUP_LOCK_SQL = (
    "SELECT pg_try_advisory_xact_lock(1129075276, 1)"
)


def cleanup_expired_buckets(
    db: Session,
    *,
    now: int | None = None,
) -> int | None:
    """
    Remove expired buckets after a grace period.

    Return None when another PostgreSQL worker
    already holds the maintenance lock.
    """

    current_time = (
        int(time.time())
        if now is None
        else now
    )

    try:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(
                text(
                    "SET LOCAL statement_timeout = '10s'"
                )
            )

            db.execute(
                text(
                    "SET LOCAL lock_timeout = '2s'"
                )
            )

            acquired = db.scalar(
                text(CLEANUP_LOCK_SQL)
            )

            if not acquired:
                db.rollback()

                return None

        return purge_expired_rate_limits(
            db,
            now=(
                current_time
                - CLEANUP_GRACE_SECONDS
            ),
        )

    except Exception:
        db.rollback()
        raise


def cleanup_once():
    with SessionLocal() as db:
        return cleanup_expired_buckets(db)


async def run_cleanup_loop(
    stop: asyncio.Event,
    *,
    interval_seconds: float = CLEANUP_INTERVAL_SECONDS,
):
    while not stop.is_set():
        try:
            await asyncio.wait_for(
                stop.wait(),
                timeout=interval_seconds,
            )

            break

        except TimeoutError:
            pass

        if stop.is_set():
            break

        try:
            await run_in_threadpool(
                cleanup_once
            )

        except Exception:
            logger.error(
                "Authentication rate limit cleanup failed"
            )


@asynccontextmanager
async def rate_limit_lifespan(app):
    stop = asyncio.Event()

    task = asyncio.create_task(
        run_cleanup_loop(stop)
    )

    try:
        yield

    finally:
        stop.set()
        await task