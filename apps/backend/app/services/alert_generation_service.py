from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.analytics.alert_engine import evaluate_caregiver_alert
from app.models import (
    CaregiverRelationshipStatus,
    PatientCaregiver,
    User,
    UserRole,
)
from app.services.alert_service import (
    create_caregiver_alert_with_status,
)
from app.services.risk_service import get_patient_risk_assessment


def generate_patient_caregiver_alerts(
    db: Session,
    patient_id: UUID,
    commit: bool = True,
) -> dict:
    """
    Evaluate a patient's adherence risk and generate
    alerts for actively linked caregivers.

    Must only be called by an authorized backend workflow.
    """

    assessment = get_patient_risk_assessment(
        db=db,
        patient_id=patient_id,
    )

    decision = evaluate_caregiver_alert(assessment)

    result = {
        "patient_id": str(patient_id),
        "risk_level": assessment["risk_level"],
        "risk_score": assessment["risk_score"],
        "should_alert": decision.should_alert,
        "caregivers_processed": 0,
        "alerts_created": 0,
        "alerts_existing": 0,
    }

    if not decision.should_alert:
        return result

    caregiver_user = aliased(User)
    patient_user = aliased(User)

    caregivers = list(
        db.scalars(
            select(PatientCaregiver.caregiver_id)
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
                PatientCaregiver.patient_id == patient_id,
                PatientCaregiver.is_active.is_(True),
                PatientCaregiver.status
                == CaregiverRelationshipStatus.ACCEPTED,
                PatientCaregiver.responded_at.is_not(None),
                caregiver_user.role == UserRole.CAREGIVER,
                caregiver_user.is_active.is_(True),
                patient_user.role == UserRole.PATIENT,
                patient_user.is_active.is_(True),
            )
            .order_by(PatientCaregiver.caregiver_id)
        ).all()
    )

    for caregiver_id in caregivers:
        _, created = create_caregiver_alert_with_status(
            db=db,
            patient_id=patient_id,
            caregiver_id=caregiver_id,
            assessment=assessment,
            severity=decision.severity,
            title=decision.title,
            message=decision.message,
            commit=False,
        )

        result["caregivers_processed"] += 1

        if created:
            result["alerts_created"] += 1
        else:
            result["alerts_existing"] += 1

    if commit:
        db.commit()

    return result