import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import datetime, timezone

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.models import (
    User,
    UserRole,
    PatientCaregiver,
    CaregiverAlert,
    CaregiverRelationshipStatus,
)
from unittest.mock import patch

from app.services.alert_generation_service import (
    generate_patient_caregiver_alerts,
)
from app.services.alert_service import create_caregiver_alert
from tests.test_alert_service import sample_assessment
from tests.test_postgresql_integration import pg_engine


pytestmark = pytest.mark.postgresql


@pytest.fixture
def pg_accounts(pg_engine):
    """Create isolated accounts for each PostgreSQL test."""

    patient_id = uuid.uuid4()
    caregiver_id = uuid.uuid4()

    with Session(pg_engine) as db:
        patient = User(
            id=patient_id,
            full_name="PostgreSQL Test Patient",
            email=f"{patient_id}@example.com",
            password_hash="test-only",
            role=UserRole.PATIENT,
            is_active=True,
        )

        caregiver = User(
            id=caregiver_id,
            full_name="PostgreSQL Test Caregiver",
            email=f"{caregiver_id}@example.com",
            password_hash="test-only",
            role=UserRole.CAREGIVER,
            is_active=True,
        )

        db.add_all([patient, caregiver])
        db.flush()

        relationship = PatientCaregiver(
            patient_id=patient_id,
            caregiver_id=caregiver_id,
            status=CaregiverRelationshipStatus.ACCEPTED,
            is_active=True,
            responded_at=datetime.now(timezone.utc),
        )

        db.add(relationship)
        db.commit()

    try:
        yield patient_id, caregiver_id

    finally:
        # Remove only the accounts created by this test.
        # Related alerts and links are removed by FK cascades.
        with Session(pg_engine) as db:
            db.execute(
                delete(User).where(
                    User.id.in_([patient_id, caregiver_id])
                )
            )
            db.commit()


def create_pg_alert(db, patient_id, caregiver_id, score=75):
    return create_caregiver_alert(
        db=db,
        patient_id=patient_id,
        caregiver_id=caregiver_id,
        assessment=sample_assessment(score),
        severity="high",
        title="PostgreSQL adherence risk",
        message="Repeated missed doses",
        commit=False,
    )


def get_patient_alerts(db, patient_id, caregiver_id):
    return list(
        db.scalars(
            select(CaregiverAlert).where(
                CaregiverAlert.patient_id == patient_id,
                CaregiverAlert.caregiver_id == caregiver_id,
            )
        ).all()
    )


def test_postgresql_alert_persistence(pg_engine, pg_accounts):
    patient_id, caregiver_id = pg_accounts

    with Session(pg_engine) as db:
        alert = create_pg_alert(
            db, patient_id, caregiver_id
        )

        alert_id = alert.id
        db.commit()

    with Session(pg_engine) as db:
        stored = db.get(CaregiverAlert, alert_id)

        assert stored is not None
        assert stored.severity == "high"
        assert stored.risk_score == 75
        assert stored.is_acknowledged is False


def test_postgresql_alert_deduplication(pg_engine, pg_accounts):
    patient_id, caregiver_id = pg_accounts

    with Session(pg_engine) as db:
        first = create_pg_alert(
            db, patient_id, caregiver_id
        )

        first_id = first.id
        db.commit()

    with Session(pg_engine) as db:
        second = create_pg_alert(
            db, patient_id, caregiver_id
        )

        assert second.id == first_id
        db.commit()

        alerts = get_patient_alerts(
            db, patient_id, caregiver_id
        )

        assert len(alerts) == 1


def test_postgresql_changed_assessment(pg_engine, pg_accounts):
    patient_id, caregiver_id = pg_accounts

    with Session(pg_engine) as db:
        first = create_pg_alert(
            db, patient_id, caregiver_id, 75
        )

        second = create_pg_alert(
            db, patient_id, caregiver_id, 85
        )

        assert first.id != second.id
        db.commit()

        alerts = get_patient_alerts(
            db, patient_id, caregiver_id
        )

        assert len(alerts) == 2


def test_postgresql_alert_rollback(pg_engine, pg_accounts):
    patient_id, caregiver_id = pg_accounts

    with Session(pg_engine) as db:
        alert = create_pg_alert(
            db, patient_id, caregiver_id
        )

        assert alert.id is not None

        db.rollback()

    with Session(pg_engine) as db:
        alerts = get_patient_alerts(
            db, patient_id, caregiver_id
        )

        assert alerts == []


def test_postgresql_concurrent_alerts(pg_engine, pg_accounts):
    patient_id, caregiver_id = pg_accounts

    barrier = Barrier(2)

    def worker():
        with Session(pg_engine) as db:
            db.execute(
                text("SET LOCAL statement_timeout = '10s'")
            )

            barrier.wait(timeout=10)

            alert = create_pg_alert(
                db, patient_id, caregiver_id
            )

            alert_id = alert.id

            # Verify that the transaction is still usable.
            assert db.execute(
                text("SELECT 1")
            ).scalar_one() == 1

            db.commit()

            return alert_id

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(worker)
        second = executor.submit(worker)

        first_id = first.result(timeout=30)
        second_id = second.result(timeout=30)

    assert first_id == second_id

    with Session(pg_engine) as db:
        alerts = get_patient_alerts(
            db, patient_id, caregiver_id
        )

        assert len(alerts) == 1

def test_postgresql_generation_counts(pg_engine, pg_accounts):
    patient_id, caregiver_id = pg_accounts

    with patch(
        "app.services.alert_generation_service.get_patient_risk_assessment",
        return_value=sample_assessment(),
    ):
        with Session(pg_engine) as db:
            first = generate_patient_caregiver_alerts(
                db, patient_id
            )

        with Session(pg_engine) as db:
            second = generate_patient_caregiver_alerts(
                db, patient_id
            )

    assert first["caregivers_processed"] == 1
    assert first["alerts_created"] == 1
    assert first["alerts_existing"] == 0

    assert second["caregivers_processed"] == 1
    assert second["alerts_created"] == 0
    assert second["alerts_existing"] == 1

    with Session(pg_engine) as db:
        assert len(
            get_patient_alerts(
                db, patient_id, caregiver_id
            )
        ) == 1


def test_postgresql_concurrent_generation_counts(
    pg_engine,
    pg_accounts,
):
    patient_id, caregiver_id = pg_accounts

    barrier = Barrier(2)

    def worker():
        with Session(pg_engine) as db:
            db.execute(
                text("SET LOCAL statement_timeout = '10s'")
            )

            barrier.wait(timeout=10)

            return generate_patient_caregiver_alerts(
                db, patient_id
            )

    with patch(
        "app.services.alert_generation_service.get_patient_risk_assessment",
        return_value=sample_assessment(),
    ):
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(worker)
            second = executor.submit(worker)

            results = [
                first.result(timeout=30),
                second.result(timeout=30),
            ]

    assert sum(
        result["alerts_created"]
        for result in results
    ) == 1

    assert sum(
        result["alerts_existing"]
        for result in results
    ) == 1

    assert all(
        result["caregivers_processed"] == 1
        for result in results
    )

    with Session(pg_engine) as db:
        assert len(
            get_patient_alerts(
                db, patient_id, caregiver_id
            )
        ) == 1