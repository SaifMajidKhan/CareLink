
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.social_identity import (
    VerifiedSocialIdentity,
)

from app.core.social_tokens import (
    SOCIAL_FLOW_LIFETIME_SECONDS,
    SOCIAL_HANDOFF_LIFETIME_SECONDS,
    verify_social_token,
    generate_social_token,
    hash_social_token,
    is_valid_social_token,
    verify_pkce_challenge,
)

from app.models import (
    SocialFlow,
    User,
    UserRole,
)

from app.schemas.user import UnifiedUserRead

from app.services.session_service import (
    as_utc,
    create_authenticated_session,
)

from app.services.social_auth_service import (
    resolve_social_account,
)

from app.services.unified_auth_service import (
    AuthenticatedRegistration,
)


class InvalidSocialFlowError(Exception):
    """Invalid, expired or previously used social flow."""


@dataclass(frozen=True)
class StartedSocialFlow:
    provider: str
    state: str = field(repr=False)
    nonce: str = field(repr=False)
    provider_verifier: str = field(repr=False)
    expires_at: datetime


@dataclass(frozen=True)
class ClaimedSocialFlow:
    provider: str
    state: str = field(repr=False)
    nonce: str = field(repr=False)
    provider_verifier: str = field(repr=False)


def utc_now():
    return datetime.now(timezone.utc)


def lock_flow(db: Session, state: str) -> SocialFlow:
    if not is_valid_social_token(state):
        raise InvalidSocialFlowError(
            "Invalid social authentication flow"
        )

    flow = db.scalar(
        select(SocialFlow)
        .where(
            SocialFlow.state_digest
            == hash_social_token(state)
        )
        .with_for_update()
        .execution_options(
            populate_existing=True
        )
    )

    if flow is None:
        raise InvalidSocialFlowError(
            "Invalid social authentication flow"
        )

    return flow


def ensure_unexpired(flow: SocialFlow):
    if as_utc(flow.expires_at) <= utc_now():
        raise InvalidSocialFlowError(
            "Invalid social authentication flow"
        )


def start_social_flow(
    db: Session,
    provider: str,
    code_challenge: str,
) -> StartedSocialFlow:

    try:
        if provider not in ("google", "facebook"):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        if not is_valid_social_token(
            code_challenge
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        state = generate_social_token()
        nonce = generate_social_token()
        provider_verifier = generate_social_token()

        now = utc_now()

        expires_at = now + timedelta(
            seconds=SOCIAL_FLOW_LIFETIME_SECONDS
        )

        flow = SocialFlow(
            state_digest=hash_social_token(state),
            provider=provider,
            code_challenge=code_challenge,
            nonce=nonce,
            provider_verifier=provider_verifier,
            status="pending",
            created_at=now,
            expires_at=expires_at,
        )

        db.add(flow)
        db.commit()

        return StartedSocialFlow(
            provider=provider,
            state=state,
            nonce=nonce,
            provider_verifier=provider_verifier,
            expires_at=expires_at,
        )

    except Exception:
        db.rollback()
        raise


def claim_social_flow(
    db: Session,
    provider: str,
    state: str,
) -> ClaimedSocialFlow:

    try:
        flow = lock_flow(db, state)

        ensure_unexpired(flow)

        if (
            flow.provider != provider
            or flow.status != "pending"
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        claimed = ClaimedSocialFlow(
            provider=flow.provider,
            state=state,
            nonce=flow.nonce,
            provider_verifier=flow.provider_verifier,
        )

        flow.status = "processing"

        db.commit()

        return claimed

    except Exception:
        db.rollback()
        raise


def complete_social_flow(
    db: Session,
    state: str,
    identity: VerifiedSocialIdentity,
) -> str:
    """
    Resolve a verified account and create a one-time handoff.

    No CareLink session is issued at this stage.
    """

    try:
        flow = lock_flow(db, state)

        ensure_unexpired(flow)

        if (
            flow.status != "processing"
            or flow.provider != identity.provider
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        # Preserve the existing mobile patient-only
        # registration contract.
        user = resolve_social_account(
            db,
            identity,
            registration_role=UserRole.PATIENT,
        )

        if (
            not user.is_active
            or user.role != UserRole.PATIENT
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        # Account resolution may have taken time.
        ensure_unexpired(flow)

        handoff = generate_social_token()

        flow.user_id = user.id
        flow.status = "ready"

        flow.nonce = None
        flow.provider_verifier = None

        flow.handoff_digest = hash_social_token(
            handoff
        )

        flow.expires_at = utc_now() + timedelta(
            seconds=SOCIAL_HANDOFF_LIFETIME_SECONDS
        )

        db.commit()

        return handoff

    except Exception:
        db.rollback()
        raise


def fail_social_flow(
    db: Session,
    provider: str,
    state: str,
) -> None:

    try:
        flow = lock_flow(db, state)

        if (
            flow.provider != provider
            or flow.status != "processing"
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        flow.status = "failed"
        flow.nonce = None
        flow.provider_verifier = None
        flow.handoff_digest = None

        db.commit()

    except Exception:
        db.rollback()
        raise



def exchange_social_flow(
    db: Session,
    state: str,
    code: str,
    code_verifier: str,
) -> AuthenticatedRegistration:

    try:
        if not is_valid_social_token(state):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        # Identify the owner without locking
        # the social flow first.

        user_id = db.scalar(
            select(SocialFlow.user_id).where(
                SocialFlow.state_digest
                == hash_social_token(state),
                SocialFlow.status == "ready",
            )
        )

        if user_id is None:
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        # Maintain account-first lock ordering.

        user = db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(
                populate_existing=True
            )
        )

        if (
            user is None
            or not user.is_active
            or user.role != UserRole.PATIENT
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        # Recheck the flow after acquiring
        # the user account lock.

        flow = lock_flow(db, state)

        if (
            flow.status != "ready"
            or flow.user_id != user.id
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        ensure_unexpired(flow)

        if not verify_social_token(
            code,
            flow.handoff_digest,
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        if not verify_pkce_challenge(
            code_verifier,
            flow.code_challenge,
        ):
            raise InvalidSocialFlowError(
                "Invalid social authentication flow"
            )

        profile = UnifiedUserRead.model_validate(
            user
        )

        flow.status = "consumed"
        flow.handoff_digest = None

        db.flush()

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
