from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    PatientCaregiver,
    CaregiverRelationshipStatus,
)

from app.services.caregiver_service import (
    caregiver_has_access,
)

from app.services.caregiver_consent_service import (
    CaregiverInvitationAlreadyExistsError,
    CaregiverInvitationNotFoundError,
    InvalidInvitationStateError,
    invite_caregiver,
    respond_to_invitation,
    revoke_caregiver_consent,
)

from tests.test_postgresql_integration import pg_engine
from tests.test_postgresql_alerts import pg_accounts


pytestmark = pytest.mark.postgresql


@pytest.fixture
def pg_consent_accounts(pg_engine, pg_accounts):
    patient_id, caregiver_id = pg_accounts

    with Session(pg_engine) as db:
        db.execute(
            delete(PatientCaregiver).where(
                PatientCaregiver.patient_id == patient_id,
                PatientCaregiver.caregiver_id == caregiver_id,
            )
        )

        db.commit()

    try:
        yield (
            patient_id,
            caregiver_id,
            f"{caregiver_id}@example.com",
        )

    finally:
        with Session(pg_engine) as db:
            db.execute(
                delete(AuditLog).where(
                    AuditLog.actor_user_id.in_(
                        [patient_id, caregiver_id]
                    )
                )
            )

            db.commit()


def test_postgresql_consent_lifecycle(
    pg_engine,
    pg_consent_accounts,
):
    patient_id, caregiver_id, email = pg_consent_accounts

    with Session(pg_engine) as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        invitation_id = invitation.id

    with Session(pg_engine) as db:
        stored = db.get(
            PatientCaregiver,
            invitation_id,
        )

        assert stored.status == (
            CaregiverRelationshipStatus.PENDING
        )

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is False

        respond_to_invitation(
            db, caregiver_id, invitation_id, True
        )

    with Session(pg_engine) as db:
        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is True

        revoke_caregiver_consent(
            db, patient_id, caregiver_id
        )

    with Session(pg_engine) as db:
        stored = db.get(
            PatientCaregiver,
            invitation_id,
        )

        assert stored.status == (
            CaregiverRelationshipStatus.REVOKED
        )

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is False


def test_postgresql_reinvitation_rejects_old_id(
    pg_engine,
    pg_consent_accounts,
):
    patient_id, caregiver_id, email = pg_consent_accounts

    with Session(pg_engine) as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        old_id = invitation.id

        respond_to_invitation(
            db, caregiver_id, old_id, False
        )

    with Session(pg_engine) as db:
        renewed = invite_caregiver(
            db, patient_id, email
        )

        new_id = renewed.id

        assert new_id != old_id

    with Session(pg_engine) as db:
        assert db.get(
            PatientCaregiver,
            old_id,
        ) is None

        with pytest.raises(
            CaregiverInvitationNotFoundError
        ):
            respond_to_invitation(
                db, caregiver_id, old_id, True
            )

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is False

        respond_to_invitation(
            db, caregiver_id, new_id, True
        )

        assert caregiver_has_access(
            db, caregiver_id, patient_id
        ) is True


def test_postgresql_concurrent_invitations(
    pg_engine,
    pg_consent_accounts,
):
    patient_id, caregiver_id, email = pg_consent_accounts

    barrier = Barrier(2)

    def worker():
        with Session(pg_engine) as db:
            db.execute(
                text("SET LOCAL statement_timeout = '10s'")
            )

            barrier.wait(timeout=10)

            try:
                invite_caregiver(
                    db, patient_id, email
                )

                return "created"

            except CaregiverInvitationAlreadyExistsError:
                return "duplicate"

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(worker)
        second = executor.submit(worker)

        results = [
            first.result(timeout=30),
            second.result(timeout=30),
        ]

    assert results.count("created") == 1
    assert results.count("duplicate") == 1

    with Session(pg_engine) as db:
        relationships = db.scalars(
            select(PatientCaregiver).where(
                PatientCaregiver.patient_id == patient_id,
                PatientCaregiver.caregiver_id == caregiver_id,
            )
        ).all()

        assert len(relationships) == 1

        assert relationships[0].status == (
            CaregiverRelationshipStatus.PENDING
        )

        audits = db.scalars(
            select(AuditLog).where(
                AuditLog.actor_user_id == patient_id,
                AuditLog.action == "caregiver.invited",
            )
        ).all()

        assert len(audits) == 1


def test_postgresql_concurrent_consent_decisions(
    pg_engine,
    pg_consent_accounts,
):
    patient_id, caregiver_id, email = pg_consent_accounts

    with Session(pg_engine) as db:
        invitation = invite_caregiver(
            db, patient_id, email
        )

        invitation_id = invitation.id

    barrier = Barrier(2)

    def worker(accept):
        with Session(pg_engine) as db:
            db.execute(
                text("SET LOCAL statement_timeout = '10s'")
            )

            barrier.wait(timeout=10)

            try:
                result = respond_to_invitation(
                    db,
                    caregiver_id,
                    invitation_id,
                    accept,
                )

                return result.status.value

            except InvalidInvitationStateError:
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(worker, True)
        second = executor.submit(worker, False)

        results = [
            first.result(timeout=30),
            second.result(timeout=30),
        ]

    assert results.count("rejected") == 1

    successful = [
        result
        for result in results
        if result != "rejected"
    ]

    assert len(successful) == 1

    with Session(pg_engine) as db:
        stored = db.get(
            PatientCaregiver,
            invitation_id,
        )

        assert stored.status.value == successful[0]

        assert stored.is_active == (
            successful[0] == "accepted"
        )

        assert stored.responded_at is not None

        audits = db.scalars(
            select(AuditLog).where(
                AuditLog.entity_id == str(invitation_id),
                AuditLog.action.in_(
                    [
                        "caregiver.invitation_accepted",
                        "caregiver.invitation_declined",
                    ]
                ),
            )
        ).all()

        assert len(audits) == 1