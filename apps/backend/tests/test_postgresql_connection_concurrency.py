from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    AuthRateLimitBucket,
    CaregiverRelationshipStatus,
    PatientCaregiver,
    User,
    UserRole,
)

from app.services.caregiver_consent_service import (
    CaregiverInvitationAlreadyExistsError,
    CaregiverInvitationNotFoundError,
    InvalidInvitationStateError,
    invite_caregiver,
    respond_to_invitation,
    revoke_caregiver_consent,
)

from app.services.caregiver_service import (
    CaregiverAlreadyLinkedError,
    caregiver_has_access,
)

from app.services.connection_service import (
    ConnectionPermissionError,
    decide_connection,
)

from app.services.rate_limit_service import (
    consume_connection_request_rate_limit,
    fingerprint_connection_actor,
)

from tests.test_postgresql_integration import pg_engine


pytestmark = pytest.mark.postgresql


@pytest.fixture
def connection_db(pg_engine):
    patient_id = uuid4()
    caregiver_id = uuid4()

    caregiver_email = (
        f"{caregiver_id}@example.com"
    )

    user_ids = [
        patient_id,
        caregiver_id,
    ]

    try:
        with Session(pg_engine) as db:
            db.add_all([
                User(
                    id=patient_id,
                    full_name="Synthetic Patient",
                    email=f"{patient_id}@example.com",
                    password_hash="synthetic-test-hash",
                    role=UserRole.PATIENT,
                ),
                User(
                    id=caregiver_id,
                    full_name="Synthetic Caregiver",
                    email=caregiver_email,
                    password_hash="synthetic-test-hash",
                    role=UserRole.CAREGIVER,
                ),
            ])

            db.commit()

        yield (
            pg_engine,
            patient_id,
            caregiver_id,
            caregiver_email,
        )

    finally:
        with Session(pg_engine) as db:
            db.execute(
                delete(AuditLog).where(
                    AuditLog.actor_user_id.in_(user_ids)
                )
            )

            db.execute(
                delete(PatientCaregiver).where(
                    PatientCaregiver.patient_id == patient_id
                )
            )

            db.execute(
                delete(User).where(
                    User.id.in_(user_ids)
                )
            )

            db.commit()


def run_jobs(engine, jobs):
    barrier = Barrier(len(jobs))

    def worker(job):
        with Session(engine) as db:
            db.execute(
                text(
                    "SET LOCAL statement_timeout = '15s'"
                )
            )

            barrier.wait(timeout=15)

            try:
                return "success", job(db)

            except (
                CaregiverInvitationAlreadyExistsError,
                CaregiverAlreadyLinkedError,
                InvalidInvitationStateError,
            ):
                db.rollback()
                return "conflict", None

            except ConnectionPermissionError:
                db.rollback()
                return "forbidden", None

            except CaregiverInvitationNotFoundError:
                db.rollback()
                return "not_found", None

    with ThreadPoolExecutor(
        max_workers=len(jobs)
    ) as executor:
        futures = [
            executor.submit(worker, job)
            for job in jobs
        ]

        return [
            future.result(timeout=40)
            for future in futures
        ]


def create_request(
    db,
    patient_id,
    caregiver_id,
):
    invitation = invite_caregiver(
        db=db,
        patient_id=patient_id,
        requested_by_caregiver_id=caregiver_id,
    )

    return invitation.id


def apply_decision(
    db,
    actor_id,
    connection_id,
    action,
):
    actor = db.get(User, actor_id)

    assert actor is not None

    return decide_connection(
        db,
        actor,
        connection_id,
        action,
    )


def relationship_state(engine, patient_id):
    with Session(engine) as db:
        rows = db.scalars(
            select(PatientCaregiver).where(
                PatientCaregiver.patient_id == patient_id
            )
        ).all()

        assert len(rows) == 1

        row = rows[0]

        return {
            "id": row.id,
            "status": row.status,
            "initiated_by": row.initiated_by,
            "is_active": row.is_active,
        }


def assert_access(
    engine,
    patient_id,
    caregiver_id,
    expected,
):
    with Session(engine) as db:
        assert caregiver_has_access(
            db,
            caregiver_id,
            patient_id,
        ) is expected


@pytest.mark.parametrize("workers", [2, 4])
def test_concurrent_connection_requests(
    connection_db,
    workers,
):
    engine, patient_id, caregiver_id, _ = connection_db

    def request(db):
        return create_request(
            db,
            patient_id,
            caregiver_id,
        )

    results = run_jobs(
        engine,
        [request] * workers,
    )

    statuses = [
        status for status, _ in results
    ]

    assert statuses.count("success") == 1

    assert statuses.count(
        "conflict"
    ) == workers - 1

    stored = relationship_state(
        engine,
        patient_id,
    )

    assert stored["status"] == (
        CaregiverRelationshipStatus.PENDING
    )

    assert stored["initiated_by"] == "caregiver"
    assert stored["is_active"] is False

    assert_access(
        engine,
        patient_id,
        caregiver_id,
        False,
    )


def test_concurrent_opposite_direction_invitations(
    connection_db,
):
    engine, patient_id, caregiver_id, email = connection_db

    def caregiver_request(db):
        return create_request(
            db,
            patient_id,
            caregiver_id,
        )

    def patient_invitation(db):
        return invite_caregiver(
            db,
            patient_id,
            caregiver_email=email,
        ).id

    results = run_jobs(
        engine,
        [
            caregiver_request,
            patient_invitation,
        ],
    )

    assert sorted(
        status for status, _ in results
    ) == [
        "conflict",
        "success",
    ]

    stored = relationship_state(
        engine,
        patient_id,
    )

    assert stored["status"] == (
        CaregiverRelationshipStatus.PENDING
    )

    assert stored["is_active"] is False

    assert_access(
        engine,
        patient_id,
        caregiver_id,
        False,
    )


def test_concurrent_accept_and_decline(connection_db):
    engine, patient_id, caregiver_id, _ = connection_db

    with Session(engine) as db:
        connection_id = create_request(
            db,
            patient_id,
            caregiver_id,
        )

    def accept(db):
        return apply_decision(
            db,
            patient_id,
            connection_id,
            "accept",
        )

    def decline(db):
        return apply_decision(
            db,
            patient_id,
            connection_id,
            "decline",
        )

    results = run_jobs(
        engine,
        [accept, decline],
    )

    assert sorted(
        status for status, _ in results
    ) == [
        "conflict",
        "success",
    ]

    stored = relationship_state(
        engine,
        patient_id,
    )

    assert stored["status"] in (
        CaregiverRelationshipStatus.ACCEPTED,
        CaregiverRelationshipStatus.DECLINED,
    )

    assert_access(
        engine,
        patient_id,
        caregiver_id,
        stored["status"]
        == CaregiverRelationshipStatus.ACCEPTED,
    )


def test_concurrent_accept_and_legacy_revoke(connection_db):
    engine, patient_id, caregiver_id, _ = connection_db

    with Session(engine) as db:
        connection_id = create_request(
            db,
            patient_id,
            caregiver_id,
        )

    def accept(db):
        return apply_decision(
            db,
            patient_id,
            connection_id,
            "accept",
        )

    def revoke(db):
        return revoke_caregiver_consent(
            db,
            patient_id,
            caregiver_id,
        ).id

    results = run_jobs(
        engine,
        [accept, revoke],
    )

    assert results[0][0] in (
        "success",
        "conflict",
    )

    assert results[1][0] == "success"

    stored = relationship_state(
        engine,
        patient_id,
    )

    assert stored["status"] == (
        CaregiverRelationshipStatus.REVOKED
    )

    assert_access(
        engine,
        patient_id,
        caregiver_id,
        False,
    )


def test_concurrent_self_approval_is_rejected(connection_db):
    engine, patient_id, caregiver_id, _ = connection_db

    with Session(engine) as db:
        connection_id = create_request(
            db,
            patient_id,
            caregiver_id,
        )

    def legacy_accept(db):
        return respond_to_invitation(
            db,
            caregiver_id,
            connection_id,
            accept=True,
        ).id

    def patient_accept(db):
        return apply_decision(
            db,
            patient_id,
            connection_id,
            "accept",
        )

    results = run_jobs(
        engine,
        [legacy_accept, patient_accept],
    )

    assert results[0][0] == "conflict"
    assert results[1][0] == "success"

    assert_access(
        engine,
        patient_id,
        caregiver_id,
        True,
    )


def test_concurrent_reinvitation_rotates_identifier(
    connection_db,
):
    engine, patient_id, caregiver_id, _ = connection_db

    with Session(engine) as db:
        old_id = create_request(
            db,
            patient_id,
            caregiver_id,
        )

        apply_decision(
            db,
            patient_id,
            old_id,
            "decline",
        )

    def request(db):
        return create_request(
            db,
            patient_id,
            caregiver_id,
        )

    results = run_jobs(
        engine,
        [request, request],
    )

    assert sorted(
        status for status, _ in results
    ) == [
        "conflict",
        "success",
    ]

    stored = relationship_state(
        engine,
        patient_id,
    )

    assert stored["id"] != old_id

    assert stored["status"] == (
        CaregiverRelationshipStatus.PENDING
    )

    with Session(engine) as db:
        assert db.get(
            PatientCaregiver,
            old_id,
        ) is None

    assert_access(
        engine,
        patient_id,
        caregiver_id,
        False,
    )


def test_invalid_connection_initiator_constraint(
    connection_db,
):
    engine, patient_id, caregiver_id, _ = connection_db

    with Session(engine) as db:
        db.add(
            PatientCaregiver(
                patient_id=patient_id,
                caregiver_id=caregiver_id,
                initiated_by="invalid",
                status=CaregiverRelationshipStatus.PENDING,
                is_active=False,
                responded_at=None,
            )
        )

        with pytest.raises(IntegrityError):
            db.commit()

        db.rollback()


def test_concurrent_connection_account_allowance(
    pg_engine,
    monkeypatch,
):
    actor_id = uuid4()

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "synthetic-connection-" + uuid4().hex,
    )

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_CONNECTION_REQUEST",
        "3",
    )

    key = fingerprint_connection_actor(
        actor_id
    )

    def consume(db):
        return consume_connection_request_rate_limit(
            db,
            actor_id,
            now=1200,
        )

    try:
        results = run_jobs(
            pg_engine,
            [consume] * 8,
        )

        assert all(
            status == "success"
            for status, _ in results
        )

        decisions = [
            decision
            for _, decision in results
        ]

        assert sum(
            result.allowed
            for result in decisions
        ) == 3

        assert sum(
            not result.allowed
            for result in decisions
        ) == 5

        with Session(pg_engine) as db:
            bucket = db.scalar(
                select(AuthRateLimitBucket).where(
                    AuthRateLimitBucket.operation
                    == "connection_request",
                    AuthRateLimitBucket.client_key
                    == key,
                )
            )

            assert bucket is not None
            assert bucket.request_count == 3

    finally:
        with Session(pg_engine) as db:
            db.execute(
                delete(AuthRateLimitBucket).where(
                    AuthRateLimitBucket.operation
                    == "connection_request",
                    AuthRateLimitBucket.client_key
                    == key,
                )
            )

            db.commit()