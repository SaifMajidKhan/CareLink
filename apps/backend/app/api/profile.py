
from fastapi import APIRouter, Depends, Response

from app.core.dependencies import get_current_user
from app.models import User
from app.schemas.user import UnifiedUserRead


router = APIRouter(
    tags=["Profile"],
)


@router.get(
    "/me",
    response_model=UnifiedUserRead,
)
def get_unified_profile(
    response: Response,
    current_user: User = Depends(get_current_user),
):
    """Return the authenticated user's unified profile."""

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return UnifiedUserRead.model_validate(
        current_user
    )
