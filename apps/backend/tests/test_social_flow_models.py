
from datetime import datetime, timedelta, timezone

import pytest

from sqlalchemy.exc import IntegrityError

from app.core.social_tokens import (
    generate_social_token,
    hash_social_token,
    create_pkce_challenge,
)

from app.models import SocialFlow, User

from tests.test_registration import client
from tests.test_postgresql_integration import pg_engine
from tests.test_auth_models import auth_db


def create_flow(**overrides):
    now = datetime.now(timezone.utc)

    values = {
        "state_digest": hash_social_token(
            generate_social_token()
        ),
        "provider": "google",
        "code_challenge": create_pkce_challenge(
            generate_social_token()
        ),
        "nonce": generate_social_token(),
        "provider_verifier": generate_social_token(),
        "status": "pending",
        "created_at": now,
        "expires_at": now + timedelta(minutes=10),
    }

    values.update(overrides)

    return SocialFlow(**values)


@pytest.mark.parametrize(
    "provider",
    ["google", "facebook"],
)
def test_valid_pending_flow(auth_db, provider):
    db, _ = auth_db

    flow = create_flow(provider=provider)

    db.add(flow)
    db.commit()

    saved = db.get(
        SocialFlow,
        flow.state_digest,
    )

    assert saved.provider == provider
    assert saved.status == "pending"
    assert saved.user_id is None
    assert saved.handoff_digest is None


def test_duplicate_state_digest_rejected(auth_db):
    db, _ = auth_db

    first = create_flow()

    db.add(first)
    db.commit()

    state_digest = first.state_digest

    db.expunge(first)

    duplicate = create_flow(
        state_digest=state_digest,
    )
    with pytest.raises(IntegrityError):
        db.add(duplicate)
        db.commit()

    db.rollback()


@pytest.mark.parametrize(
    "overrides",
    [
        {"provider": "unknown"},
        {"status": "unknown"},
        {"state_digest": "short"},
        {"code_challenge": "short"},
        {"nonce": None},
        {"provider_verifier": None},
        {"status": "ready"},
        {"status": "consumed"},
        {"status": "failed"},
        {"handoff_digest": "short"},
    ],
)
def test_invalid_flow_constraints(
    auth_db,
    overrides,
):
    db, _ = auth_db

    flow = create_flow(**overrides)

    with pytest.raises(IntegrityError):
        db.add(flow)
        db.commit()

    db.rollback()


def test_invalid_expiry_rejected(auth_db):
    db, _ = auth_db

    now = datetime.now(timezone.utc)

    flow = create_flow(
        created_at=now,
        expires_at=now - timedelta(seconds=1),
    )

    with pytest.raises(IntegrityError):
        db.add(flow)
        db.commit()

    db.rollback()


def test_valid_processing_flow(auth_db):
    db, _ = auth_db

    flow = create_flow(
        status="processing",
    )

    db.add(flow)
    db.commit()

    assert flow.status == "processing"
    assert flow.nonce is not None
    assert flow.provider_verifier is not None


def test_valid_ready_flow(auth_db):
    db, user_id = auth_db

    flow = create_flow(
        status="ready",
        user_id=user_id,
        nonce=None,
        provider_verifier=None,
        handoff_digest=hash_social_token(
            generate_social_token()
        ),
    )

    db.add(flow)
    db.commit()

    assert flow.status == "ready"
    assert flow.user_id == user_id
    assert flow.handoff_digest is not None
    assert flow.nonce is None
    assert flow.provider_verifier is None


@pytest.mark.parametrize(
    "status",
    ["consumed", "failed"],
)
def test_valid_terminal_flow(auth_db, status):
    db, _ = auth_db

    flow = create_flow(
        status=status,
        nonce=None,
        provider_verifier=None,
        handoff_digest=None,
    )

    db.add(flow)
    db.commit()

    assert flow.status == status
    assert flow.nonce is None
    assert flow.provider_verifier is None
    assert flow.handoff_digest is None


def test_complete_flow_lifecycle(auth_db):
    db, user_id = auth_db

    flow = create_flow()

    db.add(flow)
    db.commit()

    assert flow.status == "pending"

    flow.status = "processing"

    db.commit()

    assert flow.status == "processing"

    flow.status = "ready"
    flow.user_id = user_id
    flow.nonce = None
    flow.provider_verifier = None

    flow.handoff_digest = hash_social_token(
        generate_social_token()
    )

    db.commit()

    assert flow.status == "ready"

    flow.status = "consumed"
    flow.handoff_digest = None

    db.commit()

    assert flow.status == "consumed"
    assert flow.handoff_digest is None


def test_user_deletion_cascades_to_flow(auth_db):
    db, user_id = auth_db

    flow = create_flow(
        status="ready",
        user_id=user_id,
        nonce=None,
        provider_verifier=None,
        handoff_digest=hash_social_token(
            generate_social_token()
        ),
    )

    db.add(flow)
    db.commit()

    state_digest = flow.state_digest

    user = db.get(User, user_id)

    db.delete(user)
    db.commit()

    db.expire_all()

    assert db.get(
        SocialFlow,
        state_digest,
        populate_existing=True,
    ) is None
