from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user

from app.database import get_db
from app.models import User
from app.schemas.user import (
    UserCreate,
    UserRead,
    TokenResponse,
    RefreshTokenRequest,
)
from fastapi import Response

from app.services.session_service import (
    InvalidSessionError,
    create_authenticated_session,
    rotate_refresh_token,
)
from app.services.auth_service import authenticate_user
from app.services.user_service import (
    EmailAlreadyRegisteredError,
    register_patient,
    register_caregiver,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: UserCreate,
    db: Session = Depends(get_db),
):
    """Register a new patient."""

    try:
        return register_patient(db, data)

    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )


@router.post(
    "/register/caregiver",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def register_caregiver_account(
    data: UserCreate,
    db: Session = Depends(get_db),
):
    """Register a new caregiver."""

    try:
        return register_caregiver(db, data)

    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )


@router.post(
    "/login",
    response_model=TokenResponse,
)
def login(
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """Authenticate a user and create a persistent session."""

    user = authenticate_user(
        db,
        email=form_data.username,
        password=form_data.password,
    )

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password",
        headers={
            "WWW-Authenticate": "Bearer",
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
        },
    )

    if user is None:
        raise unauthorized

    try:
        credentials = create_authenticated_session(
            db,
            user_id=user.id,
        )

    except InvalidSessionError:
        raise unauthorized from None

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return TokenResponse(
        access_token=credentials.access_token,
        token_type="bearer",
        refresh_token=credentials.refresh_token,
        session_id=credentials.session_id,
        session_expires_at=credentials.expires_at,
    )

@router.post(
    "/refresh",
    response_model=TokenResponse,
)
def refresh_authentication(
    data: RefreshTokenRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Renew authentication using a single-use refresh token."""

    try:
        credentials = rotate_refresh_token(
            db,
            raw_token=data.refresh_token.get_secret_value(),
        )

    except InvalidSessionError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
            },
        ) from None

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return TokenResponse(
        access_token=credentials.access_token,
        token_type="bearer",
        refresh_token=credentials.refresh_token,
        session_id=credentials.session_id,
        session_expires_at=credentials.expires_at,
    )

@router.get(
    "/me",
    response_model=UserRead,
)
def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    """Return the authenticated user's profile."""

    return current_user