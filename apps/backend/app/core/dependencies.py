from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
)
from sqlalchemy.orm import Session

from app.core.jwt_handler import decode_access_token
from app.database import get_db
from app.models import User

from app.services.session_service import (
    InvalidSessionError,
    get_active_session,
)


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db),
) -> User:
    """Return the authenticated user with a valid session."""

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise unauthorized

    try:
        claims = decode_access_token(
            credentials.credentials
        )

        get_active_session(
            db,
            session_id=claims.session_id,
            user_id=claims.user_id,
        )

    except (ValueError, InvalidSessionError):
        raise unauthorized from None

    user = db.get(
        User,
        claims.user_id,
        populate_existing=True,
    )

    if user is None or not user.is_active:
        raise unauthorized

    return user