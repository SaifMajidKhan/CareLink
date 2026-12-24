from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
)
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database import get_db
from app.models import User, UserRole

from app.schemas.user import UnifiedUserRead

from app.schemas.profile import (
    ProfileUpdate,
    CaregiverProfileUpdate,
    CaregiverProfileRead,
    SharedPatientProfileRead,
)

from app.services.profile_service import (
    ProfilePermissionError,
    ProfileAccountUnavailableError,
    update_profile,
    update_caregiver_profile,
    get_shared_patient_profile,
)


router = APIRouter(
    tags=["Profile"],
)


def disable_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def require_caregiver_profile(
    current_user: User = Depends(get_current_user),
) -> User:

    if current_user.role != UserRole.CAREGIVER:
        raise HTTPException(
            status_code=403,
            detail="Caregiver account required",
        )

    return current_user


@router.get(
    "/me",
    response_model=UnifiedUserRead,
)
def get_unified_profile(
    response: Response,
    current_user: User = Depends(get_current_user),
):
    disable_caching(response)

    return UnifiedUserRead.model_validate(
        current_user
    )


@router.put(
    "/me",
    response_model=UnifiedUserRead,
)
def save_unified_profile(
    data: ProfileUpdate,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    disable_caching(response)

    try:
        return update_profile(
            db,
            current_user.id,
            data,
        )

    except ProfilePermissionError:
        raise HTTPException(
            status_code=403,
            detail="Profile update is not permitted",
        ) from None

    except ProfileAccountUnavailableError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


@router.get(
    "/me/caregiver-profile",
    response_model=CaregiverProfileRead,
)
def get_caregiver_profile(
    response: Response,
    caregiver: User = Depends(
        require_caregiver_profile
    ),
):
    disable_caching(response)

    return CaregiverProfileRead(
        clinic_name=caregiver.clinic_name,
    )


@router.put(
    "/me/caregiver-profile",
    response_model=CaregiverProfileRead,
)
def save_caregiver_profile(
    data: CaregiverProfileUpdate,
    response: Response,
    db: Session = Depends(get_db),
    caregiver: User = Depends(
        require_caregiver_profile
    ),
):
    disable_caching(response)

    try:
        return update_caregiver_profile(
            db,
            caregiver.id,
            data,
        )

    except ProfilePermissionError:
        raise HTTPException(
            status_code=403,
            detail="Caregiver account required",
        ) from None

    except ProfileAccountUnavailableError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


@router.get(
    "/patients/{patient_id}/profile",
    response_model=SharedPatientProfileRead,
)
def get_patient_profile(
    patient_id: UUID,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    disable_caching(response)

    result = get_shared_patient_profile(
        db,
        current_user,
        patient_id,
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Linked patient not found",
        )

    return result