from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.medications import require_patient
from app.core.dependencies import get_current_user
from app.database import get_db
from app.models import User, UserRole
from app.schemas.grouped_schedule import (
    GroupedScheduleCreate,
    GroupedScheduleRead,
    GroupedScheduleDeleteResponse,
    GroupedScheduleImportance,
    StopGroupedSchedule,
)
from app.services.audit_service import record_audit_event
from app.services.caregiver_service import caregiver_has_access
from app.services.grouped_schedule_service import (
    create_grouped_schedule,
    list_grouped_schedules,
    get_owned_group_for_update,
    stop_grouped_schedule,
    set_grouped_schedule_importance,
    delete_grouped_schedule,
    InvalidGroupedScheduleDatesError,
    GroupedScheduleExtensionError,
    GroupedScheduleHistoryError,
)


router = APIRouter(tags=["Grouped Medication Schedules"])


def require_owned_group(
    db: Session,
    patient_id: UUID,
    schedule_id: UUID,
):
    medication = get_owned_group_for_update(
        db,
        patient_id,
        schedule_id,
    )

    if medication is None:
        raise HTTPException(
            status_code=404,
            detail="Schedule not found",
        )

    return medication


@router.post(
    "/schedules",
    response_model=GroupedScheduleRead,
    status_code=201,
)
def add_grouped_schedule(
    data: GroupedScheduleCreate,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
):
    try:
        return create_grouped_schedule(
            db,
            patient.id,
            data,
        )

    except InvalidGroupedScheduleDatesError:
        raise HTTPException(
            status_code=422,
            detail="New schedules must start today or later",
        ) from None


@router.get(
    "/patients/{patient_id}/schedules",
    response_model=list[GroupedScheduleRead],
)
def get_patient_grouped_schedules(
    patient_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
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

    result = list_grouped_schedules(
        db,
        patient_id,
    )

    if not own_account:
        record_audit_event(
            db=db,
            actor_user_id=current_user.id,
            action="caregiver.schedules_viewed",
            entity_type="patient",
            entity_id=patient_id,
        )

        db.commit()

    return result


@router.post(
    "/schedules/{schedule_id}/stop",
    response_model=GroupedScheduleRead,
)
def stop_schedule(
    schedule_id: UUID,
    data: StopGroupedSchedule,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
):
    medication = require_owned_group(
        db,
        patient.id,
        schedule_id,
    )

    try:
        return stop_grouped_schedule(
            db,
            medication,
            data,
        )

    except InvalidGroupedScheduleDatesError:
        raise HTTPException(
            status_code=422,
            detail="Cannot change historical schedule days",
        ) from None

    except GroupedScheduleExtensionError:
        raise HTTPException(
            status_code=409,
            detail="Create a new schedule to extend it",
        ) from None


@router.post(
    "/schedules/{schedule_id}/important",
    response_model=GroupedScheduleRead,
)
def mark_schedule_importance(
    schedule_id: UUID,
    data: GroupedScheduleImportance,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
):
    medication = require_owned_group(
        db,
        patient.id,
        schedule_id,
    )

    return set_grouped_schedule_importance(
        db,
        medication,
        data.important,
    )


@router.delete(
    "/schedules/{schedule_id}",
    response_model=GroupedScheduleDeleteResponse,
)
def remove_grouped_schedule(
    schedule_id: UUID,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
):
    medication = require_owned_group(
        db,
        patient.id,
        schedule_id,
    )

    try:
        deleted_id = delete_grouped_schedule(
            db,
            medication,
        )

    except GroupedScheduleHistoryError:
        raise HTTPException(
            status_code=409,
            detail=(
                "This medicine has dose records. "
                "Stop it instead to preserve its history."
            ),
        ) from None

    return GroupedScheduleDeleteResponse(
        deleted=deleted_id
    )