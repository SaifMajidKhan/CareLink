from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
)
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    get_access_token_claims,
    unauthorized_credentials,
)
from app.core.jwt_handler import AccessTokenClaims
from app.database import get_db
from app.models import User

from app.schemas.account import (
    AccountDeletionSummary,
    AccountDeletionRequest,
    AccountDeletionResponse,
)

from app.services.account_service import (
    get_account_deletion_summary,
    delete_account,
)

from app.services.profile_service import (
    ProfilePermissionError,
    ProfileAccountUnavailableError,
)

from app.services.session_service import (
    InvalidSessionError,
)


router = APIRouter(
    prefix="/me",
    tags=["Account Lifecycle"],
)


@router.get(
    "/delete-summary",
    response_model=AccountDeletionSummary,
)
def deletion_summary(
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    try:
        return get_account_deletion_summary(
            db,
            current_user,
        )

    except ProfilePermissionError:
        raise HTTPException(
            status_code=403,
            detail="Self-service account deletion is not permitted",
        ) from None


@router.post(
    "/delete",
    response_model=AccountDeletionResponse,
)
def permanently_delete_account(
    data: AccountDeletionRequest,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    claims: AccessTokenClaims = Depends(
        get_access_token_claims
    ),
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    try:
        return delete_account(
            db,
            current_user.id,
            claims.session_id,
        )

    except ProfilePermissionError:
        raise HTTPException(
            status_code=403,
            detail="Self-service account deletion is not permitted",
        ) from None

    except (
        ProfileAccountUnavailableError,
        InvalidSessionError,
    ):
        raise unauthorized_credentials() from None