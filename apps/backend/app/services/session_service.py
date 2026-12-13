from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from uuid import UUID
from app.core.jwt_handler import create_access_token

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.refresh_tokens import (
    generate_refresh_token,
    hash_refresh_token,
)

from app.models import (
    AuthRefreshToken,
    AuthSession,
    User,
)


SESSION_LIFETIME_DAYS = 30


class InvalidSessionError(Exception):
    """Authentication session is invalid or unavailable."""


@dataclass(frozen=True)
class SessionCredentials:
    session_id: UUID
    user_id: UUID
    expires_at: datetime
    refresh_token: str = field(repr=False)

@dataclass(frozen=True)
class AuthenticationCredentials:
    session_id: UUID
    user_id: UUID
    expires_at: datetime
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)


def as_utc(value: datetime) -> datetime:
    """Normalize database timestamps to UTC."""

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _prepare_auth_session(
    db: Session,
    user_id: UUID,
) -> SessionCredentials:
    """Create a session and its initial refresh token."""

    try:
        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if user is None or not user.is_active:
            raise InvalidSessionError(
                "Invalid authentication session"
            )

        now = datetime.now(timezone.utc)

        expires_at = now + timedelta(
            days=SESSION_LIFETIME_DAYS
        )

        raw_token = generate_refresh_token()

        auth_session = AuthSession(
            user_id=user_id,
            created_at=now,
            expires_at=expires_at,
        )

        db.add(auth_session)
        db.flush()

        refresh_token = AuthRefreshToken(
            session_id=auth_session.id,
            token_hash=hash_refresh_token(raw_token),
            created_at=now,
            expires_at=expires_at,
        )

        db.add(refresh_token)
        db.flush()

        credentials = SessionCredentials(
            session_id=auth_session.id,
            user_id=user_id,
            expires_at=expires_at,
            refresh_token=raw_token,
        )

        return credentials

    except Exception:
        db.rollback()
        raise


def get_active_session(
    db: Session,
    session_id: UUID,
    user_id: UUID,
) -> AuthSession:
    """Return a valid session belonging to an active user."""

    auth_session = db.scalar(
        select(AuthSession)
        .join(
            User,
            User.id == AuthSession.user_id,
        )
        .where(
            AuthSession.id == session_id,
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
            User.is_active.is_(True),
        )
        .execution_options(populate_existing=True)
    )

    if auth_session is None:
        raise InvalidSessionError(
            "Invalid authentication session"
        )

    now = datetime.now(timezone.utc)

    if as_utc(auth_session.expires_at) <= now:
        raise InvalidSessionError(
            "Invalid authentication session"
        )

    return auth_session

def create_auth_session(
    db: Session,
    user_id: UUID,
) -> SessionCredentials:
    """Create and persist an authentication session."""

    try:
        credentials = _prepare_auth_session(
            db,
            user_id,
        )

        db.commit()

        return credentials

    except Exception:
        db.rollback()
        raise


def create_authenticated_session(
    db: Session,
    user_id: UUID,
) -> AuthenticationCredentials:
    """Create a session and sign its JWT atomically."""

    try:
        credentials = _prepare_auth_session(
            db,
            user_id,
        )

        access_token = create_access_token(
            user_id=credentials.user_id,
            session_id=credentials.session_id,
        )

        result = AuthenticationCredentials(
            session_id=credentials.session_id,
            user_id=credentials.user_id,
            expires_at=credentials.expires_at,
            access_token=access_token,
            refresh_token=credentials.refresh_token,
        )

        db.commit()

        return result

    except Exception:
        db.rollback()
        raise