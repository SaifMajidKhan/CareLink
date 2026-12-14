
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.social_identity import (
    VerifiedSocialIdentity,
)

from app.core.social_tokens import (
    create_pkce_challenge,
    generate_social_token,
    hash_social_token,
)

from app.models import (
    User,
    SocialIdentity,
    SocialFlow,
    AuthSession,
    AuthRefreshToken,
)

from app.services.social_flow_service import (
    InvalidSocialFlowError,
    start_social_flow,
    claim_social_flow,
    complete_social_flow,
    exchange_social_flow,
)

from tests.test_auth_models import pg_engine


pytestmark = pytest.mark.postgresql


@pytest.fixture
def social_context(pg_engine):
    identity = VerifiedSocialIdentity(
        provider="google",
        subject=f"concurrent-{uuid4().hex}",
        email=f"concurrent-{uuid4().hex}@example.com",
        full_name="Concurrent Social Test Patient",
    )

    states = []

    with Session(pg_engine) as db:
        database = db.scalar(
            text("SELECT current_database()")
        )

        assert database == "carelink_test_db"

    try:
        yield pg_engine, identity, states

    finally:
        with Session(pg_engine) as db:
            database = db.scalar(
                text("SELECT current_database()")
            )

            assert database == "carelink_test_db"

            if states:
                db.execute(
                    delete(SocialFlow).where(
                        SocialFlow.state_digest.in_(
                            [
                                hash_social_token(state)
                                for state in states
                            ]
                        )
                    )
                )

            db.execute(
                delete(User).where(
                    User.email == identity.email
                )
            )

            db.commit()


def create_pending(context):
    engine, identity, states = context

    verifier = generate_social_token()

    with Session(engine) as db:
        flow = start_social_flow(
            db,
            identity.provider,
            create_pkce_challenge(verifier),
        )

    states.append(flow.state)

    return flow, verifier


def create_processing(context):
    engine, identity, _ = context

    flow, verifier = create_pending(context)

    with Session(engine) as db:
        claim_social_flow(
            db,
            identity.provider,
            flow.state,
        )

    return flow, verifier


def create_ready(context):
    engine, identity, _ = context

    flow, verifier = create_processing(context)

    with Session(engine) as db:
        code = complete_social_flow(
            db,
            flow.state,
            identity,
        )

    return flow, verifier, code


def run_concurrently(
    engine,
    operation,
    expected_errors=(InvalidSocialFlowError,),
    workers=2,
):
    barrier = Barrier(workers)

    def worker():
        with Session(engine) as db:
            db.execute(
                text(
                    "SET LOCAL statement_timeout = '10s'"
                )
            )

            pid = db.scalar(
                text("SELECT pg_backend_pid()")
            )

            barrier.wait(timeout=15)

            try:
                result = operation(db)

                return pid, "success", result

            except expected_errors as exc:
                db.rollback()

                return pid, "rejected", type(exc).__name__

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:
        futures = [
            executor.submit(worker)
            for _ in range(workers)
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    assert len(
        {result[0] for result in results}
    ) == workers

    return results


def assert_one_winner(results):
    outcomes = [
        result[1]
        for result in results
    ]

    assert outcomes.count("success") == 1

    assert outcomes.count("rejected") == (
        len(results) - 1
    )


def assert_account_counts(
    db,
    identity,
    expected_users,
    expected_sessions,
):
    user_ids = db.scalars(
        select(User.id).where(
            User.email == identity.email
        )
    ).all()

    assert len(user_ids) == expected_users

    identities = db.scalar(
        select(func.count())
        .select_from(SocialIdentity)
        .where(
            SocialIdentity.provider
            == identity.provider,
            SocialIdentity.provider_subject
            == identity.subject,
        )
    )

    assert identities == expected_users

    session_ids = db.scalars(
        select(AuthSession.id).where(
            AuthSession.user_id.in_(user_ids)
        )
    ).all()

    assert len(session_ids) == expected_sessions

    refresh_tokens = db.scalar(
        select(func.count())
        .select_from(AuthRefreshToken)
        .where(
            AuthRefreshToken.session_id.in_(
                session_ids
            )
        )
    )

    assert refresh_tokens == expected_sessions


@pytest.mark.parametrize("workers", [2, 4])
def test_concurrent_callback_claim(
    social_context,
    workers,
):
    engine, identity, _ = social_context

    flow, _ = create_pending(social_context)

    results = run_concurrently(
        engine,
        lambda db: claim_social_flow(
            db,
            identity.provider,
            flow.state,
        ),
        workers=workers,
    )

    assert_one_winner(results)

    with Session(engine) as db:
        stored = db.get(
            SocialFlow,
            hash_social_token(flow.state),
        )

        assert stored.status == "processing"

        assert_account_counts(
            db,
            identity,
            expected_users=0,
            expected_sessions=0,
        )


@pytest.mark.parametrize("workers", [2, 4])
def test_concurrent_callback_completion(
    social_context,
    workers,
):
    engine, identity, _ = social_context

    flow, _ = create_processing(
        social_context
    )

    results = run_concurrently(
        engine,
        lambda db: complete_social_flow(
            db,
            flow.state,
            identity,
        ),
        workers=workers,
    )

    assert_one_winner(results)

    winning_code = next(
        result[2]
        for result in results
        if result[1] == "success"
    )

    with Session(engine) as db:
        stored = db.get(
            SocialFlow,
            hash_social_token(flow.state),
        )

        assert stored.status == "ready"

        assert stored.handoff_digest == (
            hash_social_token(winning_code)
        )

        assert stored.nonce is None
        assert stored.provider_verifier is None

        assert_account_counts(
            db,
            identity,
            expected_users=1,
            expected_sessions=0,
        )


@pytest.mark.parametrize("workers", [2, 4])
def test_concurrent_handoff_exchange(
    social_context,
    workers,
):
    engine, identity, _ = social_context

    flow, verifier, code = create_ready(
        social_context
    )

    results = run_concurrently(
        engine,
        lambda db: exchange_social_flow(
            db,
            flow.state,
            code,
            verifier,
        ),
        workers=workers,
    )

    assert_one_winner(results)

    with Session(engine) as db:
        stored = db.get(
            SocialFlow,
            hash_social_token(flow.state),
        )

        assert stored.status == "consumed"
        assert stored.handoff_digest is None

        assert_account_counts(
            db,
            identity,
            expected_users=1,
            expected_sessions=1,
        )


def test_independent_handoffs_can_both_succeed(
    social_context,
):
    engine, identity, _ = social_context

    first, first_verifier, first_code = (
        create_ready(social_context)
    )

    second, second_verifier, second_code = (
        create_ready(social_context)
    )

    barrier = Barrier(2)

    def exchange(state, code, verifier):
        with Session(engine) as db:
            db.execute(
                text(
                    "SET LOCAL statement_timeout = '10s'"
                )
            )

            pid = db.scalar(
                text("SELECT pg_backend_pid()")
            )

            barrier.wait(timeout=15)

            result = exchange_social_flow(
                db,
                state,
                code,
                verifier,
            )

            return (
                pid,
                result.user.id,
                result.credentials.session_id,
            )

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:
        first_future = executor.submit(
            exchange,
            first.state,
            first_code,
            first_verifier,
        )

        second_future = executor.submit(
            exchange,
            second.state,
            second_code,
            second_verifier,
        )

        first_result = first_future.result(
            timeout=30
        )

        second_result = second_future.result(
            timeout=30
        )

    assert first_result[0] != second_result[0]

    assert first_result[1] == second_result[1]

    assert first_result[2] != second_result[2]

    with Session(engine) as db:
        for flow in (first, second):
            stored = db.get(
                SocialFlow,
                hash_social_token(flow.state),
            )

            assert stored.status == "consumed"
            assert stored.handoff_digest is None

        assert_account_counts(
            db,
            identity,
            expected_users=1,
            expected_sessions=2,
        )
