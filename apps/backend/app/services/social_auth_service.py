
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database_errors import (
    is_unique_constraint_violation,
)

from app.core.security import (
    SOCIAL_ONLY_PASSWORD_HASH,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
    VerifiedSocialIdentity,
)

from app.models import (
    SocialIdentity,
    User,
    UserRole,
)

from app.schemas.user import UnifiedUserRead

from app.services.session_service import (
    create_authenticated_session,
)

from app.services.unified_auth_service import (
    AuthenticatedRegistration,
)


class SocialAccountConflictError(Exception):
    """Social account requires explicit account linking."""

class SocialAccountUnavailableError(
    InvalidSocialIdentityError
):
    """The linked account is unavailable for authentication."""

def resolve_social_account(
    db: Session,
    identity: VerifiedSocialIdentity,
    *,
    registration_role: UserRole | None = None,
) -> User:
    """
    Resolve or create an account from a verified identity.

    The caller owns the transaction and must commit or roll
    back the successful account resolution.
    """

    try:
        if identity.provider not in (
            "google",
            "facebook",
        ):
            raise InvalidSocialIdentityError(
                "Invalid social identity"
            )

        if (
            registration_role is not None
            and registration_role not in (
                UserRole.PATIENT,
                UserRole.CAREGIVER,
            )
        ):
            raise InvalidSocialIdentityError(
                "Invalid social registration role"
            )

        # Resolve the stable provider identity first.
        linked_user_id = db.scalar(
            select(SocialIdentity.user_id).where(
                SocialIdentity.provider
                == identity.provider,
                SocialIdentity.provider_subject
                == identity.subject,
            )
        )

        if linked_user_id is not None:
            # Preserve the established account and role.
            user = db.scalar(
                select(User)
                .where(User.id == linked_user_id)
                .with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

            if user is None or not user.is_active:
                raise SocialAccountUnavailableError(
                    "Social account unavailable"
                )
            # Recheck the identity after acquiring
            # the account lock.
            linked_identity = db.scalar(
                select(SocialIdentity)
                .where(
                    SocialIdentity.provider
                    == identity.provider,
                    SocialIdentity.provider_subject
                    == identity.subject,
                    SocialIdentity.user_id
                    == user.id,
                )
                .with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

            if linked_identity is None:
                raise InvalidSocialIdentityError(
                    "Invalid social identity"
                )

        else:
            # New accounts require explicit registration.
            if registration_role is None:
                raise InvalidSocialIdentityError(
                    "Social registration is required"
                )

            email = identity.email.strip().lower()

            existing_user = db.scalar(
                select(User).where(
                    User.email == email
                )
            )

            if existing_user is not None:
                # Never link accounts using email alone.
                raise SocialAccountConflictError(
                    "Social account requires explicit linking"
                )

            user = User(
                full_name=identity.full_name,
                email=email,
                password_hash=SOCIAL_ONLY_PASSWORD_HASH,
                role=registration_role,
                is_active=True,
            )

            db.add(user)
            db.flush()

            social_identity = SocialIdentity(
                user_id=user.id,
                provider=identity.provider,
                provider_subject=identity.subject,
            )

            db.add(social_identity)
            db.flush()

        return user

    except IntegrityError as exc:
        db.rollback()

        email_conflict = is_unique_constraint_violation(
            exc,
            constraint_name="ix_users_email",
            sqlite_columns=("users.email",),
        )

        identity_conflict = (
            is_unique_constraint_violation(
                exc,
                constraint_name=(
                    "uq_social_identity_provider_subject"
                ),
                sqlite_columns=(
                    "social_identities.provider",
                    "social_identities.provider_subject",
                ),
            )
        )

        if email_conflict or identity_conflict:
            raise SocialAccountConflictError(
                "Social account requires explicit linking"
            ) from None

        raise

    except Exception:
        db.rollback()
        raise

def authenticate_social_identity(
    db: Session,
    identity: VerifiedSocialIdentity,
    *,
    registration_role: UserRole | None = None,
    required_role: UserRole | None = None,
) -> AuthenticatedRegistration:
    """Resolve an identity and atomically issue a session."""

    try:
        user = resolve_social_account(
            db,
            identity,
            registration_role=registration_role,
        )

        if (
            required_role is not None
            and user.role != required_role
        ):
            raise SocialAccountUnavailableError(
                "Social account unavailable"
            )

        profile = UnifiedUserRead.model_validate(
            user
        )

        credentials = create_authenticated_session(
            db,
            user_id=user.id,
        )

        return AuthenticatedRegistration(
            user=profile,
            credentials=credentials,
        )

    except Exception:
        db.rollback()
        raise

def authenticate_native_patient(
    db: Session,
    identity: VerifiedSocialIdentity,
) -> AuthenticatedRegistration:
    """Authenticate a verified native patient identity."""

    return authenticate_social_identity(
        db,
        identity,
        registration_role=UserRole.PATIENT,
        required_role=UserRole.PATIENT,
    )