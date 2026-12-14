
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from sqlalchemy import func, select

from app.core.social_identity import (
    VerifiedSocialIdentity,
)

from app.core.social_tokens import (
    create_pkce_challenge,
    generate_social_token,
    hash_social_token,
)

from app.models import (
    AuthSession,
    AuthRefreshToken,
    SocialFlow,
    SocialIdentity,
    User,
    UserRole,
)

from app.services import social_flow_service

from app.services.social_flow_service import (
    InvalidSocialFlowError,
    start_social_flow,
    claim_social_flow,
    complete_social_flow,
    fail_social_flow,
    exchange_social_flow,
)

from app.services.social_auth_service import (
    resolve_social_account,
)

from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine
from tests.test_auth_models import auth_db


@pytest.fixture
def identity():
    return VerifiedSocialIdentity(
        provider="google",
        subject=f"subject-{uuid4().hex}",
        email=f"social-{uuid4().hex}@example.com",
        full_name="Social Flow Test User",
    )


def count(db, model):
    return db.scalar(
        select(func.count()).select_from(model)
    )


def counts(db):
    return tuple(
        count(db, model)
        for model in (
            User,
            SocialIdentity,
            AuthSession,
            AuthRefreshToken,
        )
    )


def get_flow(db, state):
    return db.get(
        SocialFlow,
        hash_social_token(state),
        populate_existing=True,
    )


def begin(db, provider="google"):
    verifier = generate_social_token()

    started = start_social_flow(
        db,
        provider,
        create_pkce_challenge(verifier),
    )

    return started, verifier


def ready(db, identity):
    started, verifier = begin(
        db,
        identity.provider,
    )

    claim_social_flow(
        db,
        identity.provider,
        started.state,
    )

    code = complete_social_flow(
        db,
        started.state,
        identity,
    )

    return started, verifier, code


def expire(db, state):
    flow = get_flow(db, state)

    now = datetime.now(timezone.utc)

    flow.created_at = now - timedelta(minutes=20)
    flow.expires_at = now - timedelta(minutes=1)

    db.commit()


# ==========================================
# Account resolution
# ==========================================


def test_account_resolution_does_not_issue_session(
    auth_db,
    identity,
):
    db, _ = auth_db

    before = counts(db)

    user = resolve_social_account(
        db,
        identity,
        registration_role=UserRole.PATIENT,
    )

    assert user.email == identity.email

    assert counts(db) == (
        before[0] + 1,
        before[1] + 1,
        before[2],
        before[3],
    )

    db.rollback()

    assert counts(db) == before


# ==========================================
# Flow creation
# ==========================================


@pytest.mark.parametrize(
    "provider",
    ["google", "facebook"],
)
def test_start_flow(auth_db, provider):
    db, _ = auth_db

    before = counts(db)

    started, verifier = begin(db, provider)

    flow = get_flow(db, started.state)

    assert flow.provider == provider
    assert flow.status == "pending"

    assert flow.state_digest != started.state

    assert flow.code_challenge == (
        create_pkce_challenge(verifier)
    )

    assert flow.nonce == started.nonce

    assert flow.provider_verifier == (
        started.provider_verifier
    )

    assert flow.user_id is None
    assert flow.handoff_digest is None

    assert counts(db) == before


@pytest.mark.parametrize(
    "provider",
    ["unknown", "", None],
)
def test_invalid_provider(auth_db, provider):
    db, _ = auth_db

    with pytest.raises(InvalidSocialFlowError):
        begin(db, provider)


@pytest.mark.parametrize(
    "challenge",
    ["", "short", "a" * 44, None],
)
def test_invalid_challenge(auth_db, challenge):
    db, _ = auth_db

    with pytest.raises(InvalidSocialFlowError):
        start_social_flow(
            db,
            "google",
            challenge,
        )


def test_started_flow_repr_hides_credentials(auth_db):
    db, _ = auth_db

    started, _ = begin(db)

    representation = repr(started)

    assert started.state not in representation
    assert started.nonce not in representation

    assert (
        started.provider_verifier
        not in representation
    )


# ==========================================
# Callback claiming
# ==========================================


def test_claim_flow(auth_db):
    db, _ = auth_db

    started, _ = begin(db)

    claimed = claim_social_flow(
        db,
        "google",
        started.state,
    )

    assert claimed.nonce == started.nonce

    assert claimed.provider_verifier == (
        started.provider_verifier
    )

    assert get_flow(
        db,
        started.state,
    ).status == "processing"


def test_callback_cannot_be_claimed_twice(auth_db):
    db, _ = auth_db

    started, _ = begin(db)

    claim_social_flow(
        db,
        "google",
        started.state,
    )

    with pytest.raises(InvalidSocialFlowError):
        claim_social_flow(
            db,
            "google",
            started.state,
        )


def test_wrong_callback_provider(auth_db):
    db, _ = auth_db

    started, _ = begin(db)

    with pytest.raises(InvalidSocialFlowError):
        claim_social_flow(
            db,
            "facebook",
            started.state,
        )

    assert get_flow(
        db,
        started.state,
    ).status == "pending"


@pytest.mark.parametrize(
    "state",
    ["invalid", "", None, "a" * 43],
)
def test_unknown_callback_state(auth_db, state):
    db, _ = auth_db

    with pytest.raises(InvalidSocialFlowError):
        claim_social_flow(
            db,
            "google",
            state,
        )


def test_expired_callback(auth_db):
    db, _ = auth_db

    started, _ = begin(db)

    expire(db, started.state)

    with pytest.raises(InvalidSocialFlowError):
        claim_social_flow(
            db,
            "google",
            started.state,
        )


# ==========================================
# Callback completion
# ==========================================


def test_completion_does_not_issue_session(
    auth_db,
    identity,
):
    db, _ = auth_db

    before = counts(db)

    started, _, code = ready(db, identity)

    flow = get_flow(db, started.state)

    assert flow.status == "ready"
    assert flow.nonce is None
    assert flow.provider_verifier is None

    assert flow.handoff_digest == (
        hash_social_token(code)
    )

    assert flow.user_id is not None

    assert counts(db) == (
        before[0] + 1,
        before[1] + 1,
        before[2],
        before[3],
    )


def test_completion_requires_claim(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, _ = begin(db)

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        complete_social_flow(
            db,
            started.state,
            identity,
        )

    assert counts(db) == before


def test_completion_rejects_wrong_provider(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, _ = begin(db)

    claim_social_flow(
        db,
        "google",
        started.state,
    )

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        complete_social_flow(
            db,
            started.state,
            replace(
                identity,
                provider="facebook",
            ),
        )

    assert counts(db) == before


def test_completion_cannot_be_repeated(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, _, _ = ready(db, identity)

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        complete_social_flow(
            db,
            started.state,
            identity,
        )

    assert counts(db) == before


def test_expired_processing_flow(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, _ = begin(db)

    claim_social_flow(
        db,
        "google",
        started.state,
    )

    expire(db, started.state)

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        complete_social_flow(
            db,
            started.state,
            identity,
        )

    assert counts(db) == before


def test_failed_flow_clears_credentials(auth_db):
    db, _ = auth_db

    started, _ = begin(db)

    claim_social_flow(
        db,
        "google",
        started.state,
    )

    fail_social_flow(
        db,
        "google",
        started.state,
    )

    flow = get_flow(db, started.state)

    assert flow.status == "failed"
    assert flow.nonce is None
    assert flow.provider_verifier is None
    assert flow.handoff_digest is None


# ==========================================
# One-time handoff exchange
# ==========================================


def test_successful_exchange(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, verifier, code = ready(
        db,
        identity,
    )

    before = counts(db)

    result = exchange_social_flow(
        db,
        started.state,
        code,
        verifier,
    )

    flow = get_flow(db, started.state)

    assert flow.status == "consumed"
    assert flow.handoff_digest is None

    assert result.user.id == flow.user_id

    assert result.user.role == UserRole.PATIENT

    assert result.credentials.access_token
    assert result.credentials.refresh_token

    assert counts(db) == (
        before[0],
        before[1],
        before[2] + 1,
        before[3] + 1,
    )


def test_handoff_cannot_be_replayed(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, verifier, code = ready(db, identity)

    exchange_social_flow(
        db,
        started.state,
        code,
        verifier,
    )

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            started.state,
            code,
            verifier,
        )

    assert counts(db) == before


def test_wrong_pkce_does_not_consume_code(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, verifier, code = ready(
        db,
        identity,
    )

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            started.state,
            code,
            generate_social_token(),
        )

    assert counts(db) == before

    assert get_flow(
        db,
        started.state,
    ).status == "ready"

    result = exchange_social_flow(
        db,
        started.state,
        code,
        verifier,
    )

    assert result.user.email == identity.email


def test_expired_handoff(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, verifier, code = ready(
        db,
        identity,
    )

    expire(db, started.state)

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            started.state,
            code,
            verifier,
        )

    assert counts(db) == before


@pytest.mark.parametrize(
    "code",
    ["", None, "invalid", "a" * 43],
)
def test_invalid_handoff(auth_db, identity, code):
    db, _ = auth_db

    started, verifier, _ = ready(db, identity)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            started.state,
            code,
            generate_social_token(),
        )


def test_disabled_account_cannot_exchange(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, verifier, code = ready(
        db,
        identity,
    )

    flow = get_flow(db, started.state)

    user = db.get(User, flow.user_id)

    user.is_active = False

    db.commit()

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            started.state,
            code,
            verifier,
        )

    assert counts(db) == before


@pytest.mark.parametrize(
    "role",
    [
        UserRole.CAREGIVER,
        UserRole.COORDINATOR,
        UserRole.ADMIN,
    ],
)
def test_nonpatient_cannot_exchange(
    auth_db,
    identity,
    role,
):
    db, _ = auth_db

    started, verifier, code = ready(
        db,
        identity,
    )

    flow = get_flow(db, started.state)

    user = db.get(User, flow.user_id)

    user.role = role

    db.commit()

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            started.state,
            code,
            verifier,
        )

    assert counts(db) == before


def test_exchange_rolls_back_on_session_failure(
    auth_db,
    identity,
    monkeypatch,
):
    db, _ = auth_db

    started, verifier, code = ready(
        db,
        identity,
    )

    before = counts(db)

    def fail_session(*args, **kwargs):
        raise RuntimeError(
            "Synthetic session failure"
        )

    with monkeypatch.context() as patch:
        patch.setattr(
            social_flow_service,
            "create_authenticated_session",
            fail_session,
        )

        with pytest.raises(RuntimeError):
            exchange_social_flow(
                db,
                started.state,
                code,
                verifier,
            )

    assert counts(db) == before

    flow = get_flow(db, started.state)

    assert flow.status == "ready"

    assert flow.handoff_digest == (
        hash_social_token(code)
    )

    result = exchange_social_flow(
        db,
        started.state,
        code,
        verifier,
    )

    assert result.user.email == identity.email

    assert get_flow(
        db,
        started.state,
    ).status == "consumed"


# ==========================================
# State-bound exchange security
# ==========================================


@pytest.mark.parametrize(
    "state",
    [
        None,
        "",
        "invalid",
        "a" * 43,
    ],
)
def test_exchange_rejects_invalid_state(
    auth_db,
    identity,
    state,
):
    db, _ = auth_db

    started, verifier, code = ready(db, identity)

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            state,
            code,
            verifier,
        )

    assert counts(db) == before

    flow = get_flow(db, started.state)

    assert flow.status == "ready"
    assert flow.handoff_digest == hash_social_token(code)

    result = exchange_social_flow(
        db,
        started.state,
        code,
        verifier,
    )

    assert result.user.email == identity.email


def test_exchange_rejects_cross_flow_credentials(
    auth_db,
    identity,
):
    db, _ = auth_db

    other_identity = replace(
        identity,
        subject=f"subject-{uuid4().hex}",
        email=f"social-{uuid4().hex}@example.com",
    )

    first, first_verifier, first_code = ready(
        db,
        identity,
    )

    second, second_verifier, second_code = ready(
        db,
        other_identity,
    )

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            first.state,
            second_code,
            second_verifier,
        )

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            second.state,
            first_code,
            first_verifier,
        )

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            first.state,
            first_code,
            second_verifier,
        )

    assert counts(db) == before

    assert get_flow(
        db,
        first.state,
    ).status == "ready"

    assert get_flow(
        db,
        second.state,
    ).status == "ready"

    first_result = exchange_social_flow(
        db,
        first.state,
        first_code,
        first_verifier,
    )

    second_result = exchange_social_flow(
        db,
        second.state,
        second_code,
        second_verifier,
    )

    assert first_result.user.email == identity.email

    assert second_result.user.email == (
        other_identity.email
    )

    assert first_result.user.id != second_result.user.id


def test_exchange_rejects_pending_flow(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, verifier = begin(db)

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            started.state,
            generate_social_token(),
            verifier,
        )

    assert counts(db) == before

    assert get_flow(
        db,
        started.state,
    ).status == "pending"


def test_exchange_rejects_failed_flow(
    auth_db,
    identity,
):
    db, _ = auth_db

    started, verifier = begin(db)

    claim_social_flow(
        db,
        "google",
        started.state,
    )

    fail_social_flow(
        db,
        "google",
        started.state,
    )

    before = counts(db)

    with pytest.raises(InvalidSocialFlowError):
        exchange_social_flow(
            db,
            started.state,
            generate_social_token(),
            verifier,
        )

    assert counts(db) == before

    assert get_flow(
        db,
        started.state,
    ).status == "failed"


@pytest.mark.parametrize(
    "provider",
    ["google", "facebook"],
)
def test_returning_patient_browser_flow(
    auth_db,
    identity,
    provider,
):
    db, _ = auth_db

    identity = replace(
        identity,
        provider=provider,
    )

    first, verifier, code = ready(
        db,
        identity,
    )

    first_result = exchange_social_flow(
        db,
        first.state,
        code,
        verifier,
    )

    before = counts(db)

    changed_identity = replace(
        identity,
        email=f"changed-{uuid4().hex}@example.com",
        full_name="Changed Provider Name",
    )

    second, verifier, code = ready(
        db,
        changed_identity,
    )

    assert counts(db) == before

    second_result = exchange_social_flow(
        db,
        second.state,
        code,
        verifier,
    )

    assert first_result.user.id == second_result.user.id

    assert second_result.user.email == identity.email

    assert second_result.user.full_name == (
        identity.full_name
    )

    assert second_result.user.role == UserRole.PATIENT

    assert (
        first_result.credentials.session_id
        != second_result.credentials.session_id
    )

    assert counts(db) == (
        before[0],
        before[1],
        before[2] + 1,
        before[3] + 1,
    )
