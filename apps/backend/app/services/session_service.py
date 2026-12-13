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

class RefreshTokenReplayError(InvalidSessionError):
    """A previously consumed refresh token was reused."""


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
            session_expires_at=credentials.expires_at,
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

def rotate_refresh_token(
    db: Session,
    raw_token: str,
) -> AuthenticationCredentials:
    """Rotate a refresh token and detect attempted reuse."""

    try:
        try:
            token_hash = hash_refresh_token(raw_token)

        except ValueError:
            raise InvalidSessionError(
                "Invalid authentication session"
            ) from None

        # Identify the associated session without locking
        # the token first.
        session_id = db.scalar(
            select(AuthRefreshToken.session_id)
            .where(
                AuthRefreshToken.token_hash == token_hash
            )
        )

        if session_id is None:
            raise InvalidSessionError(
                "Invalid authentication session"
            )

        # Identify the session owner.
        user_id = db.scalar(
            select(AuthSession.user_id)
            .where(AuthSession.id == session_id)
        )

        if user_id is None:
            raise InvalidSessionError(
                "Invalid authentication session"
            )

        # Lock the user before the session to maintain
        # a consistent authentication lock order.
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

        # Serialize refresh operations for this session.
        auth_session = db.scalar(
            select(AuthSession)
            .where(
                AuthSession.id == session_id,
                AuthSession.user_id == user_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if auth_session is None:
            raise InvalidSessionError(
                "Invalid authentication session"
            )

        # Read the latest token state after acquiring
        # the session lock.
        refresh_token = db.scalar(
            select(AuthRefreshToken)
            .where(
                AuthRefreshToken.session_id == session_id,
                AuthRefreshToken.token_hash == token_hash,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if refresh_token is None:
            raise InvalidSessionError(
                "Invalid authentication session"
            )

        now = datetime.now(timezone.utc)

        session_expires_at = as_utc(
            auth_session.expires_at
        )

        if (
            auth_session.revoked_at is not None
            or session_expires_at <= now
        ):
            raise InvalidSessionError(
                "Invalid authentication session"
            )

        # A consumed token indicates attempted reuse.
        if refresh_token.consumed_at is not None:
            auth_session.revoked_at = now

            # Revocation must survive the rejected request.
            db.commit()

            raise RefreshTokenReplayError(
                "Invalid authentication session"
            )

        if as_utc(refresh_token.expires_at) <= now:
            raise InvalidSessionError(
                "Invalid authentication session"
            )

        # Consume the existing token.
        refresh_token.consumed_at = now

        # Generate its replacement.
        replacement_raw = generate_refresh_token()

        replacement = AuthRefreshToken(
            session_id=session_id,
            token_hash=hash_refresh_token(
                replacement_raw
            ),
            created_at=now,
            expires_at=session_expires_at,
        )

        db.add(replacement)
        db.flush()

        # Issue a new session-bound access token.
        try:
            access_token = create_access_token(
                user_id=user_id,
                session_id=session_id,
                session_expires_at=session_expires_at,
            )
        except ValueError:
            raise InvalidSessionError(
                "Invalid authentication session"
            ) from None

        credentials = AuthenticationCredentials(
            session_id=session_id,
            user_id=user_id,
            expires_at=session_expires_at,
            access_token=access_token,
            refresh_token=replacement_raw,
        )

        db.commit()

        return credentials

    except RefreshTokenReplayError:
        # Revocation was already committed.
        raise

    except Exception:
        db.rollback()
        raise


def revoke_auth_session(
    db: Session,
    session_id: UUID,
    user_id: UUID,
) -> bool:
    """
    Revoke a specific authentication session.

    Returns True when the session is newly revoked.
    Returns False when the session was already revoked.

    Invalid, expired or incorrectly owned sessions
    are rejected.
    """

    try:
        # Maintain the same lock order used during
        # session creation and refresh token rotation.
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

        # Restrict revocation to the specified owner.
        auth_session = db.scalar(
            select(AuthSession)
            .where(
                AuthSession.id == session_id,
                AuthSession.user_id == user_id,
            )
            .with_for_update()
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

        # Preserve the original revocation timestamp.
        if auth_session.revoked_at is not None:
            db.commit()
            return False

        auth_session.revoked_at = now

        db.commit()

        return True

    except Exception:
        db.rollback()
        raise
