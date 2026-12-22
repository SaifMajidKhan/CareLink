from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    get_current_user,
    get_access_token_claims,
    unauthorized_credentials,
)
from app.core.rate_limit_route import (
    RateLimitedAuthRoute,
    enforce_login_account_rate_limit,
)

from app.core.jwt_handler import AccessTokenClaims
from app.core.login_requests import (
    LoginCredentials,
    parse_login_request,
)

from app.database import get_db
from app.models import User
from app.schemas.user import (
    UserCreate,
    UserRead,
    TokenResponse,
    RefreshTokenRequest,
    UnifiedRegistrationRequest,
    UnifiedTokenResponse,
    UnifiedUserRead,
    LogoutResponse,
    LogoutRequest,
)
from app.services.unified_auth_service import (
    register_and_authenticate,
)
from fastapi import Response

from app.services.session_service import (
    InvalidSessionError,
    create_authenticated_session,
    rotate_refresh_token,
    revoke_auth_session,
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
    route_class=RateLimitedAuthRoute,
)



@router.post(
    "/register",
    response_model=UserRead | UnifiedTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: UserCreate | UnifiedRegistrationRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Register a new account.

    Legacy clients receive the registered patient profile.

    Unified clients can register patient or caregiver
    accounts and receive authentication credentials
    immediately.
    """

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    try:
        if isinstance(data, UnifiedRegistrationRequest):
            result = register_and_authenticate(
                db=db,
                data=data,
            )

            return result.to_response()

        return register_patient(db, data)

    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
            headers={
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
            },
        ) from None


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
    response_model=UnifiedTokenResponse | TokenResponse,
    responses={
        422: {
            "description": "Request validation failed",
            "content": {
                "application/json": {
                    "schema": {
                        "$ref": "#/components/schemas/HTTPValidationError",
                    },
                },
            },
        },
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": [
                            "email",
                            "password",
                        ],
                        "additionalProperties": False,
                        "properties": {
                            "email": {
                                "type": "string",
                                "format": "email",
                            },
                            "password": {
                                "type": "string",
                                "format": "password",
                                "writeOnly": True,
                            },
                        },
                    },
                },
                "application/x-www-form-urlencoded": {
                    "schema": {
                        "type": "object",
                        "required": [
                            "username",
                            "password",
                        ],
                        "properties": {
                            "username": {
                                "type": "string",
                            },
                            "password": {
                                "type": "string",
                                "format": "password",
                            },
                            "grant_type": {
                                "type": "string",
                                "pattern": "^password$",
                            },
                            "scope": {
                                "type": "string",
                                "default": "",
                            },
                            "client_id": {
                                "type": "string",
                            },
                            "client_secret": {
                                "type": "string",
                                "format": "password",
                            },
                        },
                    },
                },
            },
        },
    },
)
def login(
    response: Response,
    login_data: LoginCredentials = Depends(
        parse_login_request
    ),
    db: Session = Depends(get_db),
):
    """Authenticate JSON and legacy form clients."""

    enforce_login_account_rate_limit(
    login_data.email
    )

    user = authenticate_user(
        db,
        email=login_data.email,
        password=login_data.password,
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

    user_profile = (
        UnifiedUserRead.model_validate(user)
        if login_data.unified
        else None
    )

    try:
        credentials = create_authenticated_session(
            db,
            user_id=user.id,
        )

    except InvalidSessionError:
        raise unauthorized from None

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    token_data = {
        "access_token": credentials.access_token,
        "token_type": "bearer",
        "refresh_token": credentials.refresh_token,
        "session_id": credentials.session_id,
        "session_expires_at": credentials.expires_at,
    }

    if login_data.unified:
        return UnifiedTokenResponse(
            **token_data,
            user=user_profile,
        )

    return TokenResponse(**token_data)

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



@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {
            "description": "Invalid or expired authentication credentials",
            "headers": {
                "WWW-Authenticate": {
                    "schema": {"type": "string"}
                },
                "Cache-Control": {
                    "schema": {"type": "string"}
                },
                "Pragma": {
                    "schema": {"type": "string"}
                },
            },
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["detail"],
                        "properties": {
                            "detail": {"type": "string"}
                        },
                    }
                }
            },
        }
    },
)
def logout(
    response: Response,
    data: LogoutRequest | None = None,
    claims: AccessTokenClaims = Depends(
        get_access_token_claims
    ),
    db: Session = Depends(get_db),
):
    """Revoke the current authentication session."""

    try:
        revoke_auth_session(
            db,
            session_id=claims.session_id,
            user_id=claims.user_id,
        )

    except InvalidSessionError:
        raise unauthorized_credentials() from None

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return LogoutResponse(
        signed_out=True,
    )