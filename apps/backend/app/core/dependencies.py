
from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
)
from sqlalchemy.orm import Session

from app.core.jwt_handler import (
    AccessTokenClaims,
    decode_access_token,
)
from app.database import get_db
from app.models import User
from app.services.session_service import (
    InvalidSessionError,
    get_active_session,
)


bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized_credentials() -> HTTPException:
    """Return a generic authentication failure."""

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials",
        headers={
            "WWW-Authenticate": "Bearer",
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
        },
    )


def get_access_token_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
) -> AccessTokenClaims:
    """Verify the access token and return its claims."""

    if credentials is None:
        raise unauthorized_credentials()

    try:
        return decode_access_token(
            credentials.credentials
        )

    except ValueError:
        raise unauthorized_credentials() from None


def get_current_user(
    claims: AccessTokenClaims = Depends(
        get_access_token_claims
    ),
    db: Session = Depends(get_db),
) -> User:
    """Return the authenticated user with a valid session."""

    try:
        get_active_session(
            db,
            session_id=claims.session_id,
            user_id=claims.user_id,
        )

    except InvalidSessionError:
        raise unauthorized_credentials() from None

    user = db.get(
        User,
        claims.user_id,
        populate_existing=True,
    )

    if user is None or not user.is_active:
        raise unauthorized_credentials()

    return user
