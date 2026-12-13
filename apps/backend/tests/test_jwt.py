
import base64
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
import pytest

from app.core.jwt_handler import (
    create_access_token,
    decode_access_token,
)


TEST_SECRET = (
    "carelink-jwt-test-secret-not-for-production-2026"
)

WRONG_SECRET = (
    "different-carelink-test-secret-not-for-production"
)


@pytest.fixture(autouse=True)
def configure_test_secret(monkeypatch):
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        TEST_SECRET,
    )
    monkeypatch.setenv(
        "JWT_ALGORITHM",
        "HS256",
    )
    monkeypatch.setenv(
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        "30",
    )


def valid_payload():
    now = datetime.now(timezone.utc)

    return {
        "sub": str(uuid4()),
        "sid": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(
            (now + timedelta(minutes=30)).timestamp()
        ),
        "type": "access",
    }


def sign_payload(
    payload,
    secret=TEST_SECRET,
    algorithm="HS256",
):
    return jwt.encode(
        payload,
        secret,
        algorithm=algorithm,
    )


def test_access_token_creation_and_decoding():
    user_id = uuid4()
    session_id = uuid4()

    token = create_access_token(
        user_id,
        session_id,
    )

    assert isinstance(token, str)

    claims = decode_access_token(token)

    assert claims.user_id == user_id
    assert claims.session_id == session_id


def test_invalid_token_rejected():
    with pytest.raises(ValueError):
        decode_access_token("invalid.token.value")


def test_tampered_token_rejected():
    token = create_access_token(uuid4(), uuid4())

    header, payload, signature = token.split(".")

    padding = "=" * (-len(signature) % 4)

    signature_bytes = bytearray(
        base64.urlsafe_b64decode(
            signature + padding
        )
    )

    # Modify an actual signature byte.
    signature_bytes[0] ^= 1

    modified_signature = (
        base64.urlsafe_b64encode(signature_bytes)
        .decode("ascii")
        .rstrip("=")
    )

    tampered = (
        f"{header}.{payload}.{modified_signature}"
    )

    with pytest.raises(ValueError):
        decode_access_token(tampered)


def test_expired_token_rejected():
    now = datetime.now(timezone.utc)

    payload = valid_payload()

    payload["iat"] = int(
        (now - timedelta(hours=2)).timestamp()
    )

    payload["exp"] = int(
        (now - timedelta(hours=1)).timestamp()
    )

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


def test_missing_secret_rejected(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY")

    with pytest.raises(RuntimeError):
        create_access_token(uuid4(), uuid4())


def test_wrong_signing_secret_rejected():
    token = sign_payload(
        valid_payload(),
        secret=WRONG_SECRET,
    )

    with pytest.raises(ValueError):
        decode_access_token(token)


def test_unsigned_token_rejected():
    token = jwt.encode(
        valid_payload(),
        key=None,
        algorithm="none",
    )

    with pytest.raises(ValueError):
        decode_access_token(token)


def test_alternative_signing_algorithm_rejected():
    token = sign_payload(
        valid_payload(),
        algorithm="HS384",
    )

    with pytest.raises(ValueError):
        decode_access_token(token)


@pytest.mark.parametrize(
    "claim",
    ["sub", "sid", "iat", "exp", "type"],
)
def test_missing_required_claim_rejected(claim):
    payload = valid_payload()

    del payload[claim]

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


@pytest.mark.parametrize(
    "subject",
    [
        "",
        "not-a-uuid",
        None,
        12345,
    ],
)
def test_invalid_subject_rejected(subject):
    payload = valid_payload()

    payload["sub"] = subject

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


@pytest.mark.parametrize(
    "token_type",
    [
        "refresh",
        "reset",
        "",
        None,
    ],
)
def test_invalid_token_type_rejected(token_type):
    payload = valid_payload()

    payload["type"] = token_type

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


def test_future_issued_at_rejected():
    payload = valid_payload()

    now = datetime.now(timezone.utc)

    payload["iat"] = int(
        (now + timedelta(minutes=10)).timestamp()
    )

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


def test_future_not_before_rejected():
    payload = valid_payload()

    payload["nbf"] = int(
        (
            datetime.now(timezone.utc)
            + timedelta(minutes=10)
        ).timestamp()
    )

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


@pytest.mark.parametrize(
    "claim",
    ["iat", "exp"],
)
@pytest.mark.parametrize(
    "value_type",
    ["string", "float", "boolean"],
)
def test_non_integer_timestamp_rejected(
    claim,
    value_type,
):
    payload = valid_payload()

    original = payload[claim]

    if value_type == "string":
        payload[claim] = str(original)

    elif value_type == "float":
        payload[claim] = float(original)

    else:
        payload[claim] = True

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


def test_expiration_cannot_equal_issuance():
    payload = valid_payload()

    now = int(
        datetime.now(timezone.utc).timestamp()
    )

    payload["iat"] = now + 60
    payload["exp"] = now + 60

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


@pytest.mark.parametrize(
    "secret",
    [
        "",
        "short-secret",
        " " * 32,
    ],
)
def test_invalid_secret_configuration_rejected(
    monkeypatch,
    secret,
):
    token = create_access_token(uuid4(), uuid4())

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        secret,
    )

    with pytest.raises(RuntimeError):
        create_access_token(uuid4(), uuid4())

    with pytest.raises(RuntimeError):
        decode_access_token(token)


def test_missing_secret_prevents_decoding(
    monkeypatch,
):
    token = create_access_token(uuid4(), uuid4())

    monkeypatch.delenv("JWT_SECRET_KEY")

    with pytest.raises(RuntimeError):
        decode_access_token(token)


def test_unsupported_algorithm_configuration(
    monkeypatch,
):
    token = create_access_token(uuid4(), uuid4())

    monkeypatch.setenv(
        "JWT_ALGORITHM",
        "HS384",
    )

    with pytest.raises(RuntimeError):
        create_access_token(uuid4(), uuid4())

    with pytest.raises(RuntimeError):
        decode_access_token(token)


@pytest.mark.parametrize(
    "expiration",
    [
        "0",
        "-10",
        "invalid",
        "1.5",
    ],
)
def test_invalid_expiration_configuration(
    monkeypatch,
    expiration,
):
    monkeypatch.setenv(
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        expiration,
    )

    with pytest.raises(RuntimeError):
        create_access_token(uuid4(), uuid4())


def test_token_contains_expected_claims():
    user_id = uuid4()

    token = create_access_token(user_id, uuid4())

    payload = jwt.decode(
        token,
        TEST_SECRET,
        algorithms=["HS256"],
    )

    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"
    assert payload["exp"] - payload["iat"] == 1800
    assert str(UUID(payload["sid"])) == payload["sid"]


def test_rotated_secret_invalidates_old_token(
    monkeypatch,
):
    old_token = create_access_token(uuid4(), uuid4())

    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        WRONG_SECRET,
    )

    with pytest.raises(ValueError):
        decode_access_token(old_token)

    new_user_id = uuid4()

    new_token = create_access_token(new_user_id, uuid4())

    assert (
    decode_access_token(new_token).user_id
    == new_user_id
    )

@pytest.mark.parametrize(
    "session_id",
    [
        "",
        "not-a-uuid",
        None,
        12345,
        True,
        [],
        {},
    ],
)
def test_invalid_session_identifier_rejected(
    session_id,
):
    payload = valid_payload()
    payload["sid"] = session_id

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )


def test_access_token_preserves_session_identifier():
    user_id = uuid4()
    session_id = uuid4()

    token = create_access_token(
        user_id,
        session_id,
    )

    payload = jwt.decode(
        token,
        TEST_SECRET,
        algorithms=["HS256"],
    )

    assert payload["sid"] == str(session_id)


def test_legacy_access_token_without_session_rejected():
    payload = valid_payload()

    del payload["sid"]

    with pytest.raises(ValueError):
        decode_access_token(
            sign_payload(payload)
        )

def test_access_token_expiration_capped_by_session():
    session_expiration = (
        datetime.now(timezone.utc)
        + timedelta(minutes=10)
    )

    token = create_access_token(
        uuid4(),
        uuid4(),
        session_expires_at=session_expiration,
    )

    payload = jwt.decode(
        token,
        TEST_SECRET,
        algorithms=["HS256"],
    )

    assert payload["exp"] == int(
        session_expiration.timestamp()
    )


def test_long_session_preserves_normal_jwt_lifetime():
    token = create_access_token(
        uuid4(),
        uuid4(),
        session_expires_at=(
            datetime.now(timezone.utc)
            + timedelta(days=30)
        ),
    )

    payload = jwt.decode(
        token,
        TEST_SECRET,
        algorithms=["HS256"],
    )

    assert payload["exp"] - payload["iat"] == 1800


@pytest.mark.parametrize("seconds", [-60, -1, 0])
def test_expired_session_cannot_issue_jwt(seconds):
    with pytest.raises(ValueError):
        create_access_token(
            uuid4(),
            uuid4(),
            session_expires_at=(
                datetime.now(timezone.utc)
                + timedelta(seconds=seconds)
            ),
        )


def test_naive_session_expiration_rejected():
    with pytest.raises(ValueError):
        create_access_token(
            uuid4(),
            uuid4(),
            session_expires_at=datetime.now()
            + timedelta(minutes=10),
        )


def test_session_expiration_with_timezone_offset():
    offset = timezone(timedelta(hours=5))

    expiration = (
        datetime.now(offset)
        + timedelta(minutes=10)
    )

    token = create_access_token(
        uuid4(),
        uuid4(),
        session_expires_at=expiration,
    )

    payload = jwt.decode(
        token,
        TEST_SECRET,
        algorithms=["HS256"],
    )

    assert payload["exp"] == int(
        expiration.timestamp()
    )