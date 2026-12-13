from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.refresh_tokens import hash_refresh_token

from app.models import (
    AuthRefreshToken,
    AuthSession,
    User,
    UserRole,
)

from app.services.session_service import (
    InvalidSessionError,
    RefreshTokenReplayError,
    create_authenticated_session,
    get_active_session,
    rotate_refresh_token,
)

from tests.test_postgresql_integration import pg_engine


pytestmark = pytest.mark.postgresql


@pytest.fixture
def concurrent_auth_user(pg_engine):
    """Create a committed test user visible to all workers."""

    with Session(pg_engine) as db:
        database = db.execute(
            text("SELECT current_database()")
        ).scalar_one()

        assert database == "carelink_test_db"

        user = User(
            full_name="Concurrent Authentication Test",
            email=f"auth-concurrency-{uuid4().hex}@example.com",
            password_hash="test-only-placeholder",
            role=UserRole.PATIENT,
            is_active=True,
        )

        db.add(user)
        db.flush()

        user_id = user.id

        db.commit()

    try:
        yield user_id

    finally:
        with Session(pg_engine) as db:
            user = db.get(User, user_id)

            if user is not None:
                db.delete(user)
                db.commit()


def create_credentials(engine, user_id):
    with Session(engine) as db:
        return create_authenticated_session(
            db,
            user_id,
        )


def run_concurrent_rotations(engine, raw_tokens):
    """Rotate credentials using independent DB connections."""

    barrier = Barrier(len(raw_tokens))

    def worker(raw_token):
        with Session(engine) as db:
            db.execute(
                text(
                    "SET LOCAL statement_timeout = '10s'"
                )
            )

            backend_pid = db.execute(
                text("SELECT pg_backend_pid()")
            ).scalar_one()

            barrier.wait(timeout=15)

            try:
                credentials = rotate_refresh_token(
                    db,
                    raw_token,
                )

                return (
                    "success",
                    credentials,
                    backend_pid,
                )

            except RefreshTokenReplayError:
                return (
                    "replay",
                    None,
                    backend_pid,
                )

            except InvalidSessionError:
                return (
                    "invalid",
                    None,
                    backend_pid,
                )

    with ThreadPoolExecutor(
        max_workers=len(raw_tokens)
    ) as executor:
        futures = [
            executor.submit(worker, token)
            for token in raw_tokens
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    # Prove that workers used separate PostgreSQL
    # connections rather than sharing a transaction.
    backend_pids = {
        result[2]
        for result in results
    }

    assert len(backend_pids) == len(raw_tokens)

    return results


def get_session_tokens(db, session_id):
    return db.scalars(
        select(AuthRefreshToken).where(
            AuthRefreshToken.session_id == session_id
        )
    ).all()


@pytest.mark.parametrize("attempt", range(5))
def test_simultaneous_refresh_token_reuse(
    pg_engine,
    concurrent_auth_user,
    attempt,
):
    original = create_credentials(
        pg_engine,
        concurrent_auth_user,
    )

    results = run_concurrent_rotations(
        pg_engine,
        [
            original.refresh_token,
            original.refresh_token,
        ],
    )

    outcomes = sorted(
        result[0]
        for result in results
    )

    assert outcomes == [
        "replay",
        "success",
    ]

    renewed = next(
        result[1]
        for result in results
        if result[0] == "success"
    )

    with Session(pg_engine) as db:
        auth_session = db.get(
            AuthSession,
            original.session_id,
        )

        assert auth_session.revoked_at is not None

        tokens = get_session_tokens(
            db,
            original.session_id,
        )

        # Only one replacement was created.
        assert len(tokens) == 2

        consumed = [
            token
            for token in tokens
            if token.consumed_at is not None
        ]

        unconsumed = [
            token
            for token in tokens
            if token.consumed_at is None
        ]

        assert len(consumed) == 1
        assert len(unconsumed) == 1

        assert consumed[0].token_hash == (
            hash_refresh_token(
                original.refresh_token
            )
        )

        assert unconsumed[0].token_hash == (
            hash_refresh_token(
                renewed.refresh_token
            )
        )

        # Even the successful request's credentials
        # must now belong to a revoked session.
        with pytest.raises(InvalidSessionError):
            get_active_session(
                db,
                renewed.session_id,
                concurrent_auth_user,
            )

        with pytest.raises(InvalidSessionError):
            rotate_refresh_token(
                db,
                renewed.refresh_token,
            )


def test_concurrent_independent_sessions(
    pg_engine,
    concurrent_auth_user,
):
    first = create_credentials(
        pg_engine,
        concurrent_auth_user,
    )

    second = create_credentials(
        pg_engine,
        concurrent_auth_user,
    )

    results = run_concurrent_rotations(
        pg_engine,
        [
            first.refresh_token,
            second.refresh_token,
        ],
    )

    assert all(
        result[0] == "success"
        for result in results
    )

    assert results[0][1].session_id == (
        first.session_id
    )

    assert results[1][1].session_id == (
        second.session_id
    )

    with Session(pg_engine) as db:
        for original in (first, second):
            session = get_active_session(
                db,
                original.session_id,
                concurrent_auth_user,
            )

            assert session.revoked_at is None

            tokens = get_session_tokens(
                db,
                original.session_id,
            )

            assert len(tokens) == 2

            assert sum(
                token.consumed_at is None
                for token in tokens
            ) == 1


def test_concurrent_replay_preserves_other_session(
    pg_engine,
    concurrent_auth_user,
):
    first = create_credentials(
        pg_engine,
        concurrent_auth_user,
    )

    second = create_credentials(
        pg_engine,
        concurrent_auth_user,
    )

    results = run_concurrent_rotations(
        pg_engine,
        [
            first.refresh_token,
            first.refresh_token,
            second.refresh_token,
        ],
    )

    outcomes = sorted(
        result[0]
        for result in results
    )

    assert outcomes == [
        "replay",
        "success",
        "success",
    ]

    assert results[2][0] == "success"

    with Session(pg_engine) as db:
        first_session = db.get(
            AuthSession,
            first.session_id,
        )

        second_session = db.get(
            AuthSession,
            second.session_id,
        )

        assert first_session.revoked_at is not None
        assert second_session.revoked_at is None

        assert len(
            get_session_tokens(
                db,
                first.session_id,
            )
        ) == 2

        assert len(
            get_session_tokens(
                db,
                second.session_id,
            )
        ) == 2

        assert get_active_session(
            db,
            second.session_id,
            concurrent_auth_user,
        ) is not None


def test_three_simultaneous_refresh_requests(
    pg_engine,
    concurrent_auth_user,
):
    original = create_credentials(
        pg_engine,
        concurrent_auth_user,
    )

    results = run_concurrent_rotations(
        pg_engine,
        [
            original.refresh_token,
            original.refresh_token,
            original.refresh_token,
        ],
    )

    outcomes = sorted(
        result[0]
        for result in results
    )

    assert outcomes == [
        "invalid",
        "replay",
        "success",
    ]

    with Session(pg_engine) as db:
        auth_session = db.get(
            AuthSession,
            original.session_id,
        )

        assert auth_session.revoked_at is not None

        tokens = get_session_tokens(
            db,
            original.session_id,
        )

        assert len(tokens) == 2

        assert sum(
            token.consumed_at is not None
            for token in tokens
        ) == 1


def test_replay_revocation_visible_across_connections(
    pg_engine,
    concurrent_auth_user,
):
    original = create_credentials(
        pg_engine,
        concurrent_auth_user,
    )

    with Session(pg_engine) as db:
        renewed = rotate_refresh_token(
            db,
            original.refresh_token,
        )

    with Session(pg_engine) as db:
        with pytest.raises(RefreshTokenReplayError):
            rotate_refresh_token(
                db,
                original.refresh_token,
            )

        db.rollback()

    # A fresh database session must still observe
    # the committed revocation.
    with Session(pg_engine) as db:
        auth_session = db.get(
            AuthSession,
            original.session_id,
        )

        assert auth_session.revoked_at is not None

        with pytest.raises(InvalidSessionError):
            get_active_session(
                db,
                original.session_id,
                concurrent_auth_user,
            )

        with pytest.raises(InvalidSessionError):
            rotate_refresh_token(
                db,
                renewed.refresh_token,
            )