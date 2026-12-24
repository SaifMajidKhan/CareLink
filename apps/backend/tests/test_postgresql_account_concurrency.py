from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import (
    User,
    AuthSession,
    AuthRefreshToken,
    AuditLog,
    Medication,
    SocialIdentity,
    SocialFlow,
)

from app.schemas.profile import ProfileUpdate

from app.services.account_service import delete_account

from app.services.profile_service import (
    update_profile,
    ProfileAccountUnavailableError,
)

from app.services.session_service import (
    InvalidSessionError,
    get_active_session,
    rotate_refresh_token,
)

from app.services.social_flow_service import (
    InvalidSocialFlowError,
    exchange_social_flow,
)

from app.services.caregiver_service import caregiver_has_access

from app.services.caregiver_consent_service import (
    invite_caregiver,
)

from app.services.connection_service import decide_connection

from app.services.audit_service import record_audit_event

from app.core.social_tokens import hash_social_token

from tests.test_postgresql_integration import pg_engine

from tests.test_postgresql_connection_concurrency import (
    connection_db,
)

from tests.test_postgresql_refresh_concurrency import (
    create_credentials,
)

from tests.test_postgresql_social_concurrency import (
    social_context,
    create_ready,
)


pytestmark = pytest.mark.postgresql


def run_operations(
    engine,
    operations,
    first_lock=None,
    user_id=None,
):
    barrier = Barrier(len(operations))

    def worker(index, operation):
        with Session(engine) as db:

            assert db.scalar(
                text("SELECT current_database()")
            ) == "carelink_test_db"

            db.execute(
                text(
                    "SET LOCAL statement_timeout = '15s'"
                )
            )

            pid = db.scalar(
                text("SELECT pg_backend_pid()")
            )

            if first_lock == index:
                user = db.scalar(
                    select(User)
                    .where(User.id == user_id)
                    .with_for_update()
                )

                assert user is not None

            barrier.wait(timeout=15)

            try:
                result = operation(db)

                return "success", result, pid

            except (
                InvalidSessionError,
                ProfileAccountUnavailableError,
                InvalidSocialFlowError,
            ):
                db.rollback()

                return "rejected", None, pid

    with ThreadPoolExecutor(
        max_workers=len(operations)
    ) as executor:

        futures = [
            executor.submit(worker, index, operation)
            for index, operation in enumerate(operations)
        ]

        results = [
            future.result(timeout=40)
            for future in futures
        ]

    assert len({
        result[2] for result in results
    }) == len(operations)

    return results


def assert_account_removed(
    engine,
    user_id,
    credentials,
):
    with Session(engine) as db:

        assert db.get(User, user_id) is None

        assert db.scalar(
            select(AuthSession).where(
                AuthSession.user_id == user_id
            )
        ) is None

        for credential in credentials:

            assert db.scalar(
                select(AuthRefreshToken).where(
                    AuthRefreshToken.session_id
                    == credential.session_id
                )
            ) is None

            with pytest.raises(InvalidSessionError):
                get_active_session(
                    db,
                    session_id=credential.session_id,
                    user_id=user_id,
                )

            with pytest.raises(InvalidSessionError):
                rotate_refresh_token(
                    db,
                    credential.refresh_token,
                )


@pytest.mark.parametrize("workers", [2, 4])
def test_concurrent_account_deletion(
    connection_db,
    workers,
):
    engine, patient_id, caregiver_id, _ = connection_db

    credentials = create_credentials(
        engine,
        patient_id,
    )

    def remove(db):
        return delete_account(
            db,
            patient_id,
            credentials.session_id,
        )

    results = run_operations(
        engine,
        [remove] * workers,
    )

    outcomes = [
        result[0] for result in results
    ]

    assert outcomes.count("success") == 1
    assert outcomes.count("rejected") == workers - 1

    assert_account_removed(
        engine,
        patient_id,
        [credentials],
    )

    with Session(engine) as db:
        assert db.get(User, caregiver_id) is not None


@pytest.mark.parametrize(
    "first_operation",
    ["delete", "refresh"],
)
def test_deletion_refresh_transaction_order(
    connection_db,
    first_operation,
):
    engine, patient_id, _, _ = connection_db

    original = create_credentials(
        engine,
        patient_id,
    )

    secondary = create_credentials(
        engine,
        patient_id,
    )

    def remove(db):
        return delete_account(
            db,
            patient_id,
            original.session_id,
        )

    def refresh(db):
        return rotate_refresh_token(
            db,
            secondary.refresh_token,
        )

    removed, refreshed = run_operations(
        engine,
        [remove, refresh],
        first_lock=(
            0 if first_operation == "delete" else 1
        ),
        user_id=patient_id,
    )

    assert removed[0] == "success"

    credentials = [original, secondary]

    if first_operation == "delete":
        assert refreshed[0] == "rejected"

    else:
        assert refreshed[0] == "success"

        credentials.append(refreshed[1])

    assert_account_removed(
        engine,
        patient_id,
        credentials,
    )


@pytest.mark.parametrize(
    "first_operation",
    ["delete", "profile"],
)
def test_deletion_profile_transaction_order(
    connection_db,
    first_operation,
):
    engine, patient_id, _, _ = connection_db

    credentials = create_credentials(
        engine,
        patient_id,
    )

    def remove(db):
        return delete_account(
            db,
            patient_id,
            credentials.session_id,
        )

    def profile(db):
        return update_profile(
            db,
            patient_id,
            ProfileUpdate(
                name="Concurrent Updated Patient",
                condition="both",
            ),
        )

    removed, updated = run_operations(
        engine,
        [remove, profile],
        first_lock=(
            0 if first_operation == "delete" else 1
        ),
        user_id=patient_id,
    )

    assert removed[0] == "success"

    if first_operation == "delete":
        assert updated[0] == "rejected"

    else:
        assert updated[0] == "success"

    assert_account_removed(
        engine,
        patient_id,
        [credentials],
    )

    with Session(engine) as db:
        assert db.scalar(
            select(AuditLog).where(
                AuditLog.entity_id == str(patient_id)
            )
        ) is None


@pytest.mark.parametrize(
    "first_operation",
    ["delete", "exchange"],
)
def test_deletion_social_exchange_transaction_order(
    social_context,
    first_operation,
):
    engine, identity, _ = social_context

    flow, verifier, code = create_ready(
        social_context
    )

    with Session(engine) as db:
        user_id = db.scalar(
            select(User.id).where(
                User.email == identity.email
            )
        )

        assert user_id is not None

    original = create_credentials(
        engine,
        user_id,
    )

    def remove(db):
        return delete_account(
            db,
            user_id,
            original.session_id,
        )

    def exchange(db):
        return exchange_social_flow(
            db,
            flow.state,
            code,
            verifier,
        )

    removed, exchanged = run_operations(
        engine,
        [remove, exchange],
        first_lock=(
            0 if first_operation == "delete" else 1
        ),
        user_id=user_id,
    )

    assert removed[0] == "success"

    credentials = [original]

    if first_operation == "delete":
        assert exchanged[0] == "rejected"

    else:
        assert exchanged[0] == "success"

        credentials.append(
            exchanged[1].credentials
        )

    assert_account_removed(
        engine,
        user_id,
        credentials,
    )

    with Session(engine) as db:

        assert db.scalar(
            select(SocialIdentity).where(
                SocialIdentity.user_id == user_id
            )
        ) is None

        assert db.get(
            SocialFlow,
            hash_social_token(flow.state),
        ) is None


def test_account_deletion_rolls_back_on_commit_failure(
    connection_db,
    monkeypatch,
):
    engine, patient_id, _, _ = connection_db

    credentials = create_credentials(
        engine,
        patient_id,
    )

    medication_id = uuid4()

    with Session(engine) as db:

        db.add(
            Medication(
                id=medication_id,
                patient_id=patient_id,
                name="Synthetic Test Medicine",
                dosage="Synthetic Test Dosage",
                start_date=date.today(),
            )
        )

        audit = record_audit_event(
            db=db,
            actor_user_id=patient_id,
            action="test.account_deletion_rollback",
            entity_type="user",
            entity_id=patient_id,
        )

        audit_id = audit.id

        db.commit()

    def fail_commit():
        raise RuntimeError(
            "Synthetic transaction failure"
        )

    with Session(engine) as db:

        with monkeypatch.context() as patch:

            patch.setattr(
                db,
                "commit",
                fail_commit,
            )

            with pytest.raises(
                RuntimeError,
                match="Synthetic transaction failure",
            ):
                delete_account(
                    db,
                    patient_id,
                    credentials.session_id,
                )

    # Verify rollback from an independent connection.

    with Session(engine) as db:

        assert db.get(User, patient_id) is not None

        assert db.get(
            Medication,
            medication_id,
        ) is not None

        assert db.get(
            AuditLog,
            audit_id,
        ) is not None

        assert get_active_session(
            db,
            session_id=credentials.session_id,
            user_id=patient_id,
        ) is not None

    # Verify that a legitimate retry succeeds.

    with Session(engine) as db:
        result = delete_account(
            db,
            patient_id,
            credentials.session_id,
        )

        assert result.deleted is True

    assert_account_removed(
        engine,
        patient_id,
        [credentials],
    )

    with Session(engine) as db:

        assert db.get(
            Medication,
            medication_id,
        ) is None

        assert db.get(
            AuditLog,
            audit_id,
        ) is None


def test_wrong_session_cannot_delete_account(
    connection_db,
):
    engine, patient_id, caregiver_id, _ = connection_db

    caregiver_credentials = create_credentials(
        engine,
        caregiver_id,
    )

    with Session(engine) as db:

        with pytest.raises(InvalidSessionError):
            delete_account(
                db,
                patient_id,
                caregiver_credentials.session_id,
            )

    with Session(engine) as db:

        assert db.get(
            User,
            patient_id,
        ) is not None

        assert db.get(
            User,
            caregiver_id,
        ) is not None


def test_deletion_and_shared_access(
    connection_db,
):
    engine, patient_id, caregiver_id, _ = connection_db

    credentials = create_credentials(
        engine,
        patient_id,
    )

    with Session(engine) as db:

        connection = invite_caregiver(
            db=db,
            patient_id=patient_id,
            requested_by_caregiver_id=caregiver_id,
        )

        connection_id = connection.id

        patient = db.get(User, patient_id)

        assert decide_connection(
            db,
            patient,
            connection_id,
            "accept",
        ) == "active"

    def remove(db):
        return delete_account(
            db,
            patient_id,
            credentials.session_id,
        )

    def view(db):
        allowed = caregiver_has_access(
            db,
            caregiver_id,
            patient_id,
        )

        if allowed:
            record_audit_event(
                db=db,
                actor_user_id=caregiver_id,
                action="test.concurrent_profile_view",
                entity_type="patient",
                entity_id=patient_id,
            )

        db.commit()

        return allowed

    removed, viewed = run_operations(
        engine,
        [remove, view],
    )

    assert removed[0] == "success"
    assert viewed[0] == "success"

    with Session(engine) as db:

        assert caregiver_has_access(
            db,
            caregiver_id,
            patient_id,
        ) is False

        assert db.scalar(
            select(AuditLog).where(
                AuditLog.entity_id == str(patient_id)
            )
        ) is None

        assert db.get(
            User,
            caregiver_id,
        ) is not None