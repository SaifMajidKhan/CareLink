
from uuid import uuid4

import pytest

from sqlalchemy import (
    CheckConstraint,
    MetaData,
    create_engine,
    event,
)

from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import (
    Base,
    User,
    UserRole,
    PatientCaregiver,
    CaregiverRelationshipStatus,
)

from app.services.caregiver_service import (
    caregiver_has_access,
)

from tests.consent_helpers import (
    create_accepted_relationship,
)

from tests import test_caregiver_consent_security as security


REMOVED_CONSTRAINTS = {
    "ck_patient_caregivers_ck_caregiver_consent_active",
    "ck_patient_caregivers_ck_caregiver_consent_response",
}


MALFORMED_CONSENT_STATES = [
    pytest.param(
        CaregiverRelationshipStatus.ACCEPTED,
        False,
        id="accepted-inactive",
    ),
    pytest.param(
        CaregiverRelationshipStatus.PENDING,
        True,
        id="pending-active",
    ),
    pytest.param(
        CaregiverRelationshipStatus.DECLINED,
        True,
        id="declined-active",
    ),
    pytest.param(
        CaregiverRelationshipStatus.REVOKED,
        True,
        id="revoked-active",
    ),
    pytest.param(
        None,
        True,
        id="null-active",
    ),
    pytest.param(
        None,
        False,
        id="null-inactive",
    ),
]


@pytest.fixture
def legacy_security_accounts():
    """
    Create an isolated SQLite database simulating
    the older caregiver consent schema.

    Never modify production ORM metadata or
    connect to the development database.
    """

    engine = create_engine(
        "sqlite://",
        connect_args={
            "check_same_thread": False,
        },
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    try:
        legacy_metadata = MetaData()

        # Clone all tables into separate metadata.
        for table in Base.metadata.sorted_tables:
            table.to_metadata(legacy_metadata)

        legacy_table = legacy_metadata.tables[
            "patient_caregivers"
        ]

        original_table = PatientCaregiver.__table__

        # Allow legacy NULL consent statuses.
        legacy_table.c.status.nullable = True

        removed = set()

        # Remove only the two newer consent
        # consistency constraints from the clone.
        for constraint in list(
            legacy_table.constraints
        ):
            if (
                isinstance(
                    constraint,
                    CheckConstraint,
                )
                and constraint.name
                in REMOVED_CONSTRAINTS
            ):
                removed.add(constraint.name)

                legacy_table.constraints.remove(
                    constraint
                )

        assert removed == REMOVED_CONSTRAINTS

        # Verify production metadata is unchanged.
        assert original_table.c.status.nullable is False

        original_constraints = {
            constraint.name
            for constraint in original_table.constraints
            if isinstance(
                constraint,
                CheckConstraint,
            )
        }

        assert REMOVED_CONSTRAINTS.issubset(
            original_constraints
        )

        assert (
            legacy_table is not original_table
        )

        legacy_metadata.create_all(engine)

        TestSession = sessionmaker(bind=engine)

        patient_id = uuid4()
        caregiver_id = uuid4()

        caregiver_email = (
            "legacycaregiver@example.com"
        )

        with TestSession() as db:
            patient = User(
                id=patient_id,
                full_name="Legacy Test Patient",
                email="legacypatient@example.com",
                password_hash="test-only",
                role=UserRole.PATIENT,
                is_active=True,
            )

            caregiver = User(
                id=caregiver_id,
                full_name="Legacy Test Caregiver",
                email=caregiver_email,
                password_hash="test-only",
                role=UserRole.CAREGIVER,
                is_active=True,
            )

            db.add_all([
                patient,
                caregiver,
            ])

            db.commit()

            create_accepted_relationship(
                db,
                patient_id,
                caregiver_email,
            )

            # Positive control: valid consent
            # must authorize access.
            assert caregiver_has_access(
                db,
                caregiver_id,
                patient_id,
            )

        yield (
            TestSession,
            patient_id,
            caregiver_id,
        )

    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "consent_status,is_active",
    MALFORMED_CONSENT_STATES,
)
def test_legacy_consent_denies_access(
    legacy_security_accounts,
    consent_status,
    is_active,
):
    security.test_invalid_consent_states_deny_access(
        legacy_security_accounts,
        consent_status,
        is_active,
    )


@pytest.mark.parametrize(
    "consent_status,is_active",
    MALFORMED_CONSENT_STATES,
)
def test_legacy_consent_prevents_alert_creation(
    legacy_security_accounts,
    consent_status,
    is_active,
):
    security.test_invalid_consent_prevents_alert_creation(
        legacy_security_accounts,
        consent_status,
        is_active,
    )


@pytest.mark.parametrize(
    "consent_status,is_active",
    MALFORMED_CONSENT_STATES,
)
def test_legacy_consent_hides_existing_alerts(
    legacy_security_accounts,
    consent_status,
    is_active,
):
    security.test_invalid_consent_hides_existing_alerts(
        legacy_security_accounts,
        consent_status,
        is_active,
    )


@pytest.mark.parametrize(
    "consent_status,is_active",
    MALFORMED_CONSENT_STATES,
)
def test_legacy_consent_prevents_acknowledgment(
    legacy_security_accounts,
    consent_status,
    is_active,
):
    security.test_invalid_consent_prevents_alert_acknowledgment(
        legacy_security_accounts,
        consent_status,
        is_active,
    )


@pytest.mark.parametrize(
    "consent_status,is_active",
    MALFORMED_CONSENT_STATES,
)
def test_legacy_consent_excluded_from_generation(
    legacy_security_accounts,
    consent_status,
    is_active,
):
    security.test_invalid_consent_excluded_from_alert_generation(
        legacy_security_accounts,
        consent_status,
        is_active,
    )
