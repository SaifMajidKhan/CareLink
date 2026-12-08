import hashlib
import json

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.models import (
    CaregiverAlert,
    CaregiverRelationshipStatus,
    PatientCaregiver,
    User,
    UserRole,
)
from app.services.caregiver_service import caregiver_has_access
from app.services.audit_service import record_audit_event
from sqlalchemy.dialects.postgresql import insert as pg_insert

class AlertAccessDeniedError(Exception):
    pass


class AlertNotFoundError(Exception):
    pass


def assessment_fingerprint(assessment: dict) -> str:
    """
    Create a stable fingerprint from the assessment result.

    Identical assessment results produce the same fingerprint.
    """

    relevant = {
        "risk_level": assessment["risk_level"],
        "risk_score": assessment["risk_score"],
        "confidence": assessment["confidence"],
        "trend": assessment.get("trend"),
        "metrics": assessment.get("metrics", {}),
        "reasons": assessment.get("reasons", []),
    }

    payload = json.dumps(
        relevant,
        sort_keys=True,
        default=str,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def create_caregiver_alert(
    db: Session,
    patient_id: UUID,
    caregiver_id: UUID,
    assessment: dict,
    severity: str,
    title: str,
    message: str,
    commit: bool = True,
) -> CaregiverAlert:
    """
    Backward-compatible alert creation interface.
    """

    alert, _ = create_caregiver_alert_with_status(
        db=db,
        patient_id=patient_id,
        caregiver_id=caregiver_id,
        assessment=assessment,
        severity=severity,
        title=title,
        message=message,
        commit=commit,
    )

    return alert


def create_caregiver_alert_with_status(
    db: Session,
    patient_id: UUID,
    caregiver_id: UUID,
    assessment: dict,
    severity: str,
    title: str,
    message: str,
    commit: bool = True,
) -> tuple[CaregiverAlert, bool]:
    """
    Return the alert and whether it was newly created.
    """

    if not caregiver_has_access(
        db,
        caregiver_id,
        patient_id,
    ):
        raise AlertAccessDeniedError()

    fingerprint = assessment_fingerprint(assessment)

    existing_query = select(CaregiverAlert).where(
        CaregiverAlert.patient_id == patient_id,
        CaregiverAlert.caregiver_id == caregiver_id,
        CaregiverAlert.assessment_fingerprint == fingerprint,
    )

    existing = db.scalar(existing_query)

    if existing is not None:
        return existing, False

    values = {
        "patient_id": patient_id,
        "caregiver_id": caregiver_id,
        "severity": severity,
        "title": title,
        "message": message,
        "risk_score": assessment["risk_score"],
        "assessment_fingerprint": fingerprint,
        "is_acknowledged": False,
    }

    if db.get_bind().dialect.name == "postgresql":
        statement = (
            pg_insert(CaregiverAlert)
            .values(**values)
            .on_conflict_do_nothing(
                index_elements=[
                    "caregiver_id",
                    "patient_id",
                    "assessment_fingerprint",
                ]
            )
            .returning(CaregiverAlert.id)
        )

        inserted_id = db.execute(
            statement
        ).scalar_one_or_none()

        created = inserted_id is not None

        if created:
            alert = db.get(
                CaregiverAlert,
                inserted_id,
            )
        else:
            alert = db.scalar(existing_query)

        if alert is None:
            raise RuntimeError(
                "Caregiver alert could not be retrieved"
            )

        if commit:
            db.commit()
            db.refresh(alert)

        return alert, created

    # SQLite fallback.
    alert = CaregiverAlert(**values)
    db.add(alert)

    if not commit:
        db.flush()
        return alert, True

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        existing = db.scalar(existing_query)

        if existing is None:
            raise

        return existing, False

    db.refresh(alert)

    return alert, True




def list_caregiver_alerts(
    db: Session,
    caregiver_id: UUID,
) -> list[CaregiverAlert]:
    """List alerts only for currently authorized relationships."""

    caregiver_user = aliased(User)
    patient_user = aliased(User)

    alerts = db.scalars(
        select(CaregiverAlert)
        .join(
            PatientCaregiver,
            (
                CaregiverAlert.patient_id
                == PatientCaregiver.patient_id
            )
            & (
                CaregiverAlert.caregiver_id
                == PatientCaregiver.caregiver_id
            ),
        )
        .join(
            caregiver_user,
            PatientCaregiver.caregiver_id
            == caregiver_user.id,
        )
        .join(
            patient_user,
            PatientCaregiver.patient_id
            == patient_user.id,
        )
        .where(
            CaregiverAlert.caregiver_id == caregiver_id,
            PatientCaregiver.is_active.is_(True),
            PatientCaregiver.status
            == CaregiverRelationshipStatus.ACCEPTED,
            PatientCaregiver.responded_at.is_not(None),
            caregiver_user.role == UserRole.CAREGIVER,
            caregiver_user.is_active.is_(True),
            patient_user.role == UserRole.PATIENT,
            patient_user.is_active.is_(True),
        )
        .order_by(CaregiverAlert.created_at.desc())
    ).all()

    return list(alerts)



def acknowledge_caregiver_alert(
    db: Session,
    caregiver_id: UUID,
    alert_id: UUID,
) -> CaregiverAlert:
    """
    Acknowledge an alert owned by the caregiver,
    provided patient access is still active.
    """

    alert = db.scalar(
        select(CaregiverAlert).where(
            CaregiverAlert.id == alert_id,
            CaregiverAlert.caregiver_id == caregiver_id,
        )
    )

    if alert is None:
        raise AlertNotFoundError()

    if not caregiver_has_access(
        db,
        caregiver_id,
        alert.patient_id,
    ):
        raise AlertNotFoundError()

    if not alert.is_acknowledged:
        alert.is_acknowledged = True
        alert.acknowledged_at = datetime.now(timezone.utc)

        record_audit_event(
            db=db,
            actor_user_id=caregiver_id,
            action="caregiver_alert.acknowledged",
            entity_type="caregiver_alert",
            entity_id=alert.id,
            details={
                "patient_id": str(alert.patient_id),
                "severity": alert.severity,
            },
        )

        db.commit()
        db.refresh(alert)

    return alert