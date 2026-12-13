
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.refresh_tokens import hash_refresh_token

from app.models import (
    AuthSession,
    AuthRefreshToken,
    User,
)

from app.services.session_service import (
    InvalidSessionError,
    get_active_session,
    revoke_auth_session,
    rotate_refresh_token,
)

from tests.test_postgresql_integration import pg_engine

from tests.test_postgresql_refresh_concurrency import (
    concurrent_auth_user,
    create_credentials,
)


pytestmark = pytest.mark.postgresql


# ==========================================
# Concurrent execution helper
# ==========================================


def run_concurrent_operations(engine, operations):
    barrier = Barrier(len(operations))

    def worker(operation):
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
                result = operation(db)

                return (
                    "success",
                    result,
                    backend_pid,
                )

            except InvalidSessionError:
                return (
                    "invalid",
                    None,
                    backend_pid,
                )

    with ThreadPoolExecutor(
        max_workers=len(operations)
    ) as executor:
        futures = [
            executor.submit(worker, operation)
            for operation in operations
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    backend_pids = {
        result[2]
        for result in results
    }

    assert len(backend_pids) == len(operations)

    return results


def assert_revoked(engine, credentials, user_id):
    with Session(engine) as db:
        session = db.get(
            AuthSession,
            credentials.session_id,
        )

        assert session is not None
        assert session.revoked_at is not None

        with pytest.raises(InvalidSessionError):
            get_active_session(
                db,
                credentials.session_id,
                user_id,
            )

        with pytest.raises(InvalidSessionError):
            rotate_refresh_token(
                db,
                credentials.refresh_token,
            )


def get_revocation_timestamp(engine, session_id):
    with Session(engine) as db:
        session = db.get(
            AuthSession,
            session_id,
        )

        assert session is not None

        return session.revoked_at


# ==========================================
# Logout versus refresh
# ==========================================


@pytest.mark.parametrize("attempt", range(5))
def test_concurrent_logout_and_refresh(
    pg_engine,
    concurrent_auth_user,
    attempt,
):
    user_id = concurrent_auth_user

    original = create_credentials(
        pg_engine,
        user_id,
    )

    def logout_operation(db):
        return revoke_auth_session(
            db,
            original.session_id,
            user_id,
        )

    def refresh_operation(db):
        return rotate_refresh_token(
            db,
            original.refresh_token,
        )

    logout_result, refresh_result = (
        run_concurrent_operations(
            pg_engine,
            [
                logout_operation,
                refresh_operation,
            ],
        )
    )

    assert logout_result[0] == "success"
    assert logout_result[1] is True

    assert refresh_result[0] in (
        "success",
        "invalid",
    )

    assert_revoked(
        pg_engine,
        original,
        user_id,
    )

    if refresh_result[0] == "success":
        renewed = refresh_result[1]

        assert renewed.session_id == (
            original.session_id
        )

        assert_revoked(
            pg_engine,
            renewed,
            user_id,
        )

    with Session(pg_engine) as db:
        tokens = db.scalars(
            select(AuthRefreshToken).where(
                AuthRefreshToken.session_id
                == original.session_id
            )
        ).all()

        expected_count = (
            2
            if refresh_result[0] == "success"
            else 1
        )

        assert len(tokens) == expected_count

        original_token = next(
            token
            for token in tokens
            if token.token_hash
            == hash_refresh_token(
                original.refresh_token
            )
        )

        if refresh_result[0] == "success":
            assert original_token.consumed_at is not None
        else:
            assert original_token.consumed_at is None


# ==========================================
# Simultaneous logout requests
# ==========================================


@pytest.mark.parametrize("attempt", range(3))
def test_simultaneous_logout_is_idempotent(
    pg_engine,
    concurrent_auth_user,
    attempt,
):
    user_id = concurrent_auth_user

    credentials = create_credentials(
        pg_engine,
        user_id,
    )

    def logout_operation(db):
        return revoke_auth_session(
            db,
            credentials.session_id,
            user_id,
        )

    results = run_concurrent_operations(
        pg_engine,
        [
            logout_operation,
            logout_operation,
        ],
    )

    assert all(
        result[0] == "success"
        for result in results
    )

    assert sorted(
        result[1]
        for result in results
    ) == [False, True]

    original_timestamp = get_revocation_timestamp(
        pg_engine,
        credentials.session_id,
    )

    assert original_timestamp is not None

    with Session(pg_engine) as db:
        assert revoke_auth_session(
            db,
            credentials.session_id,
            user_id,
        ) is False

    assert get_revocation_timestamp(
        pg_engine,
        credentials.session_id,
    ) == original_timestamp

    assert_revoked(
        pg_engine,
        credentials,
        user_id,
    )


# ==========================================
# Independent device sessions
# ==========================================


def test_concurrent_logout_preserves_other_session(
    pg_engine,
    concurrent_auth_user,
):
    user_id = concurrent_auth_user

    first = create_credentials(
        pg_engine,
        user_id,
    )

    second = create_credentials(
        pg_engine,
        user_id,
    )

    def logout_operation(db):
        return revoke_auth_session(
            db,
            first.session_id,
            user_id,
        )

    def refresh_operation(db):
        return rotate_refresh_token(
            db,
            second.refresh_token,
        )

    logout_result, refresh_result = (
        run_concurrent_operations(
            pg_engine,
            [
                logout_operation,
                refresh_operation,
            ],
        )
    )

    assert logout_result[0] == "success"
    assert logout_result[1] is True

    assert refresh_result[0] == "success"

    renewed = refresh_result[1]

    assert renewed.session_id == second.session_id

    assert_revoked(
        pg_engine,
        first,
        user_id,
    )

    with Session(pg_engine) as db:
        assert get_active_session(
            db,
            second.session_id,
            user_id,
        ) is not None

        session = db.get(
            AuthSession,
            second.session_id,
        )

        assert session.revoked_at is None

        next_credentials = rotate_refresh_token(
            db,
            renewed.refresh_token,
        )

        assert next_credentials.session_id == (
            second.session_id
        )


def test_concurrent_logout_of_independent_sessions(
    pg_engine,
    concurrent_auth_user,
):
    user_id = concurrent_auth_user

    first = create_credentials(
        pg_engine,
        user_id,
    )

    second = create_credentials(
        pg_engine,
        user_id,
    )

    third = create_credentials(
        pg_engine,
        user_id,
    )

    def logout_first(db):
        return revoke_auth_session(
            db,
            first.session_id,
            user_id,
        )

    def logout_second(db):
        return revoke_auth_session(
            db,
            second.session_id,
            user_id,
        )

    results = run_concurrent_operations(
        pg_engine,
        [
            logout_first,
            logout_second,
        ],
    )

    assert all(
        result[0] == "success"
        and result[1] is True
        for result in results
    )

    assert_revoked(
        pg_engine,
        first,
        user_id,
    )

    assert_revoked(
        pg_engine,
        second,
        user_id,
    )

    with Session(pg_engine) as db:
        assert get_active_session(
            db,
            third.session_id,
            user_id,
        ) is not None

        renewed = rotate_refresh_token(
            db,
            third.refresh_token,
        )

        assert renewed.session_id == third.session_id


# ==========================================
# Deterministic transaction ordering
# ==========================================


@pytest.mark.parametrize(
    "first_operation",
    ["logout", "refresh"],
)
def test_logout_refresh_transaction_order(
    pg_engine,
    concurrent_auth_user,
    first_operation,
):
    user_id = concurrent_auth_user

    original = create_credentials(
        pg_engine,
        user_id,
    )

    barrier = Barrier(2)

    def worker(operation, acquire_first):
        with Session(pg_engine) as db:
            db.execute(
                text(
                    "SET LOCAL statement_timeout = '10s'"
                )
            )

            backend_pid = db.execute(
                text("SELECT pg_backend_pid()")
            ).scalar_one()

            if acquire_first:
                # Acquire the same user row lock
                # used by both authentication services.
                user = db.scalar(
                    select(User)
                    .where(User.id == user_id)
                    .with_for_update()
                )

                assert user is not None

            barrier.wait(timeout=15)

            try:
                if operation == "logout":
                    result = revoke_auth_session(
                        db,
                        original.session_id,
                        user_id,
                    )
                else:
                    result = rotate_refresh_token(
                        db,
                        original.refresh_token,
                    )

                return (
                    "success",
                    result,
                    backend_pid,
                )

            except InvalidSessionError:
                return (
                    "invalid",
                    None,
                    backend_pid,
                )

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:
        logout_future = executor.submit(
            worker,
            "logout",
            first_operation == "logout",
        )

        refresh_future = executor.submit(
            worker,
            "refresh",
            first_operation == "refresh",
        )

        logout_result = logout_future.result(
            timeout=30
        )

        refresh_result = refresh_future.result(
            timeout=30
        )

    assert logout_result[2] != refresh_result[2]

    assert logout_result[0] == "success"
    assert logout_result[1] is True

    if first_operation == "logout":
        assert refresh_result[0] == "invalid"

    else:
        assert refresh_result[0] == "success"

        renewed = refresh_result[1]

        assert renewed.session_id == (
            original.session_id
        )

        assert_revoked(
            pg_engine,
            renewed,
            user_id,
        )

    assert_revoked(
        pg_engine,
        original,
        user_id,
    )
