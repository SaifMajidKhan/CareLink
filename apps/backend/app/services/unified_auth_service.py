
from dataclasses import dataclass, field

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.database_errors import (
    is_unique_constraint_violation,
)

from app.models import UserRole
from app.schemas.user import (
    UnifiedRegistrationRequest,
    UnifiedUserRead,
    UnifiedTokenResponse,
)
from app.services.user_service import (
    EmailAlreadyRegisteredError,
    prepare_user_registration,
)
from app.services.session_service import (
    AuthenticationCredentials,
    create_authenticated_session,
)


@dataclass(frozen=True)
class AuthenticatedRegistration:
    """Result of successful registration and authentication."""

    user: UnifiedUserRead

    credentials: AuthenticationCredentials = field(
        repr=False
    )

    def to_response(self) -> UnifiedTokenResponse:
        """Build the compatible authentication response."""

        return UnifiedTokenResponse(
            access_token=self.credentials.access_token,
            token_type="bearer",
            refresh_token=self.credentials.refresh_token,
            session_id=self.credentials.session_id,
            session_expires_at=self.credentials.expires_at,
            user=self.user,
        )


def register_and_authenticate(
    db: Session,
    data: UnifiedRegistrationRequest,
) -> AuthenticatedRegistration:
    """
    Register a user and issue authentication credentials
    within a single database transaction.

    If account preparation or session creation fails,
    the entire registration is rolled back.
    """

    try:
        role = UserRole(data.role)

        user = prepare_user_registration(
            db=db,
            data=data.to_user_create(),
            role=role,
        )

        user_profile = UnifiedUserRead.model_validate(
            user
        )

        credentials = create_authenticated_session(
            db=db,
            user_id=user.id,
        )

        return AuthenticatedRegistration(
            user=user_profile,
            credentials=credentials,
        )

    except IntegrityError as exc:
        db.rollback()

        if is_unique_constraint_violation(
            exc,
            constraint_name="ix_users_email",
            sqlite_columns=("users.email",),
        ):
            raise EmailAlreadyRegisteredError() from None

        raise

    except Exception:
        db.rollback()
        raise
