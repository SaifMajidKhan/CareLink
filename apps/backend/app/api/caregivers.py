
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.medications import require_patient
from app.api.caregiver_dashboard import require_caregiver
from app.database import get_db
from app.models import User

from app.core.rate_limit_route import (
    enforce_connection_request_rate_limit,
    rate_limit_error_responses,
)
from app.schemas.caregiver import (
    CaregiverLinkCreate,
    CaregiverLinkRead,
)
from app.services.caregiver_service import (
    CaregiverAlreadyLinkedError,
    CaregiverNotFoundError,
)
from app.services.caregiver_consent_service import (
    CaregiverInvitationAlreadyExistsError,
    CaregiverInvitationNotFoundError,
    InvalidInvitationStateError,
    InvalidPatientError,
    invite_caregiver,
    list_patient_relationships,
    list_caregiver_invitations,
    respond_to_invitation,
    revoke_caregiver_consent,
)


router = APIRouter(
    prefix="/caregivers",
    tags=["Caregiver Management"],
)


@router.post(
    "",
    response_model=CaregiverLinkRead,
    status_code=status.HTTP_201_CREATED,
    responses=rate_limit_error_responses(),
)
def add_caregiver(
    data: CaregiverLinkCreate,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
):
    """Send an invitation to an existing caregiver."""

    enforce_connection_request_rate_limit(
        patient.id
    )

    try:
        return invite_caregiver(
            db=db,
            patient_id=patient.id,
            caregiver_email=str(data.caregiver_email),
            relationship_type=data.relationship_type,
        )

    except CaregiverNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Active caregiver account not found",
        )

    except CaregiverAlreadyLinkedError:
        raise HTTPException(
            status_code=409,
            detail="Caregiver is already linked",
        )

    except CaregiverInvitationAlreadyExistsError:
        raise HTTPException(
            status_code=409,
            detail="Caregiver invitation already exists",
        )

    except InvalidPatientError:
        raise HTTPException(
            status_code=403,
            detail="Active patient account required",
        )


@router.get(
    "",
    response_model=list[CaregiverLinkRead],
)
def get_my_caregivers(
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
):
    """Return caregiver relationships and consent statuses."""

    try:
        return list_patient_relationships(
            db=db,
            patient_id=patient.id,
        )

    except InvalidPatientError:
        raise HTTPException(
            status_code=403,
            detail="Active patient account required",
        )


@router.delete(
    "/{caregiver_id}",
    response_model=CaregiverLinkRead,
)
def remove_caregiver(
    caregiver_id: UUID,
    db: Session = Depends(get_db),
    patient: User = Depends(require_patient),
):
    """Revoke accepted consent or cancel an invitation."""

    try:
        return revoke_caregiver_consent(
            db=db,
            patient_id=patient.id,
            caregiver_id=caregiver_id,
        )

    except CaregiverInvitationNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Caregiver relationship not found",
        )

    except InvalidInvitationStateError:
        raise HTTPException(
            status_code=409,
            detail="Relationship cannot be revoked",
        )

    except InvalidPatientError:
        raise HTTPException(
            status_code=403,
            detail="Active patient account required",
        )


@router.get(
    "/invitations",
    response_model=list[CaregiverLinkRead],
)
def get_my_invitations(
    db: Session = Depends(get_db),
    caregiver: User = Depends(require_caregiver),
):
    """Return pending invitations for this caregiver."""

    try:
        return list_caregiver_invitations(
            db=db,
            caregiver_id=caregiver.id,
        )

    except CaregiverNotFoundError:
        raise HTTPException(
            status_code=403,
            detail="Active caregiver account required",
        )


def handle_invitation_response(
    db: Session,
    caregiver_id: UUID,
    invitation_id: UUID,
    accept: bool,
) -> CaregiverLinkRead:
    """Handle a caregiver's consent decision."""

    try:
        return CaregiverLinkRead.model_validate(
            respond_to_invitation(
                db=db,
                caregiver_id=caregiver_id,
                invitation_id=invitation_id,
                accept=accept,
            )
        )

    except CaregiverInvitationNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Invitation not found",
        )

    except InvalidInvitationStateError:
        raise HTTPException(
            status_code=409,
            detail="Invitation is no longer pending",
        )

    except InvalidPatientError:
        raise HTTPException(
            status_code=409,
            detail="Patient account is unavailable",
        )

    except CaregiverNotFoundError:
        raise HTTPException(
            status_code=403,
            detail="Active caregiver account required",
        )


@router.patch(
    "/invitations/{invitation_id}/accept",
    response_model=CaregiverLinkRead,
)
def accept_invitation(
    invitation_id: UUID,
    db: Session = Depends(get_db),
    caregiver: User = Depends(require_caregiver),
):
    """Accept a pending caregiver invitation."""

    return handle_invitation_response(
        db=db,
        caregiver_id=caregiver.id,
        invitation_id=invitation_id,
        accept=True,
    )


@router.patch(
    "/invitations/{invitation_id}/decline",
    response_model=CaregiverLinkRead,
)
def decline_invitation(
    invitation_id: UUID,
    db: Session = Depends(get_db),
    caregiver: User = Depends(require_caregiver),
):
    """Decline a pending caregiver invitation."""

    return handle_invitation_response(
        db=db,
        caregiver_id=caregiver.id,
        invitation_id=invitation_id,
        accept=False,
    )
