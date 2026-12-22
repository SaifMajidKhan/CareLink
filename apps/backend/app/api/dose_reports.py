from datetime import date
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.api.medications import require_patient
from app.core.dependencies import get_current_user
from app.database import get_db
from app.models import User, UserRole

from app.schemas.dose_report import (
    DoseReportCreate,
    DoseReportRead,
    ScheduledDoseRead,
    ReportingSummary,
)

from app.services.audit_service import (
    record_audit_event,
)

from app.services.caregiver_service import (
    caregiver_has_access,
)

from app.services.dose_report_service import (
    save_dose_report,
    list_patient_doses,
    get_reporting_summary,
    ReportScheduleNotFoundError,
    InvalidReportOccurrenceError,
    ReportVersionConflictError,
    ReportRequestConflictError,
    InvalidReportDateRangeError,
)


router = APIRouter(tags=["Dose Reporting"])


def require_patient_read_access(
    db: Session,
    current_user: User,
    patient_id: UUID,
) -> bool:
    """Return whether the request is the patient's own."""

    own_account = (
        current_user.role == UserRole.PATIENT
        and current_user.id == patient_id
    )

    if not own_account:
        if (
            current_user.role != UserRole.CAREGIVER
            or not caregiver_has_access(
                db,
                current_user.id,
                patient_id,
            )
        ):
            raise HTTPException(
                status_code=404,
                detail="Linked patient not found",
            )

    return own_account


@router.post(
    "/reports",
    response_model=DoseReportRead,
)
def report_dose(
    data: DoseReportCreate,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
):
    try:
        return save_dose_report(
            db,
            patient.id,
            data,
        )

    except ReportScheduleNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Schedule not found",
        ) from None

    except InvalidReportOccurrenceError:
        raise HTTPException(
            status_code=422,
            detail="Invalid scheduled dose occurrence",
        ) from None

    except ReportVersionConflictError:
        raise HTTPException(
            status_code=409,
            detail=(
                "Report changed on another device. "
                "Refresh before correcting it."
            ),
        ) from None

    except ReportRequestConflictError:
        raise HTTPException(
            status_code=409,
            detail=(
                "Request ID was reused "
                "with different content"
            ),
        ) from None


@router.get(
    "/patients/{patient_id}/doses",
    response_model=list[ScheduledDoseRead],
)
def get_patient_doses(
    patient_id: UUID,
    start: date,
    end: date,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    own_account = require_patient_read_access(
        db,
        current_user,
        patient_id,
    )

    try:
        result = list_patient_doses(
            db,
            patient_id,
            start,
            end,
        )

    except InvalidReportDateRangeError:
        raise HTTPException(
            status_code=422,
            detail="Choose a valid range of at most 90 days",
        ) from None

    if not own_account:
        record_audit_event(
            db=db,
            actor_user_id=current_user.id,
            action="caregiver.doses_viewed",
            entity_type="patient",
            entity_id=patient_id,
        )

        db.commit()

    return result


@router.get(
    "/patients/{patient_id}/summary",
    response_model=ReportingSummary,
)
def patient_summary(
    patient_id: UUID,
    start: date,
    end: date,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    own_account = require_patient_read_access(
        db,
        current_user,
        patient_id,
    )

    try:
        result = get_reporting_summary(
            db,
            patient_id,
            start,
            end,
        )

    except InvalidReportDateRangeError:
        raise HTTPException(
            status_code=422,
            detail="Choose a valid range of at most 90 days",
        ) from None

    if not own_account:
        record_audit_event(
            db=db,
            actor_user_id=current_user.id,
            action="caregiver.reporting_summary_viewed",
            entity_type="patient",
            entity_id=patient_id,
        )

        db.commit()

    return result