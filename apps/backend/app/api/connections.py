from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.caregiver_dashboard import require_caregiver
from app.core.dependencies import get_current_user
from app.database import get_db
from app.models import User, UserRole
from app.core.rate_limit_route import (
    enforce_connection_request_rate_limit,
    rate_limit_error_responses,
)

from app.schemas.connection import (
    ConnectionRead,
    ConnectionRequest,
    ConnectionRequestRead,
    ConnectionDecision,
    ConnectionDecisionRead,
)

from app.services.caregiver_consent_service import (
    CaregiverInvitationAlreadyExistsError,
    CaregiverInvitationNotFoundError,
    InvalidInvitationStateError,
    InvalidPatientError,
    invite_caregiver,
)
from app.services.caregiver_service import (
    CaregiverAlreadyLinkedError,
    CaregiverNotFoundError,
)
from app.services.connection_service import (
    ConnectionPermissionError,
    decide_connection,
    list_connections,
)


router = APIRouter(
    prefix="/connections",
    tags=["Connections"],
)


def require_connection_participant(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role not in (
        UserRole.PATIENT,
        UserRole.CAREGIVER,
    ):
        raise HTTPException(
            status_code=403,
            detail="Patient or caregiver account required",
        )

    return current_user


@router.get(
    "",
    response_model=list[ConnectionRead],
)
def get_connections(
    response: Response,
    db: Session = Depends(get_db),
    actor: User = Depends(require_connection_participant),
):
    response.headers["Cache-Control"] = "no-store"

    return list_connections(db, actor)


@router.post(
    "",
    response_model=ConnectionRequestRead,
    status_code=201,
    responses=rate_limit_error_responses(),
)
def request_connection(
    data: ConnectionRequest,
    db: Session = Depends(get_db),
    caregiver: User = Depends(require_caregiver),
):
    enforce_connection_request_rate_limit(
        caregiver.id
    )

    try:
        invitation = invite_caregiver(
            db=db,
            patient_id=data.patient_id,
            requested_by_caregiver_id=caregiver.id,
        )

        return ConnectionRequestRead(
            id=invitation.id,
            state="pending",
        )

    except InvalidPatientError:
        raise HTTPException(
            status_code=404,
            detail="Active patient account not found",
        ) from None

    except CaregiverNotFoundError:
        raise HTTPException(
            status_code=403,
            detail="Active caregiver account required",
        ) from None

    except (
        CaregiverAlreadyLinkedError,
        CaregiverInvitationAlreadyExistsError,
    ):
        raise HTTPException(
            status_code=409,
            detail="A request or connection already exists",
        ) from None


@router.post(
    "/{connection_id}",
    response_model=ConnectionDecisionRead,
)
def respond_to_connection(
    connection_id: UUID,
    data: ConnectionDecision,
    db: Session = Depends(get_db),
    actor: User = Depends(require_connection_participant),
):
    try:
        state = decide_connection(
            db=db,
            actor=actor,
            connection_id=connection_id,
            action=data.action,
        )

        return ConnectionDecisionRead(state=state)

    except CaregiverInvitationNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Connection not found",
        ) from None

    except ConnectionPermissionError:
        raise HTTPException(
            status_code=403,
            detail="Cannot perform this connection action",
        ) from None

    except InvalidInvitationStateError:
        raise HTTPException(
            status_code=409,
            detail="Connection is not in a valid state for this action",
        ) from None