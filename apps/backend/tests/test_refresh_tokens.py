import re
from hashlib import sha256

import pytest

from app.core.refresh_tokens import (
    generate_refresh_token,
    hash_refresh_token,
    is_valid_refresh_token,
)


def test_generated_token_has_expected_length():
    token = generate_refresh_token()

    assert len(token) == 43


def test_generated_token_is_url_safe():
    token = generate_refresh_token()

    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)


def test_generated_token_passes_validation():
    assert is_valid_refresh_token(
        generate_refresh_token()
    )


def test_generated_tokens_are_unique():
    tokens = {
        generate_refresh_token()
        for _ in range(1000)
    }

    assert len(tokens) == 1000


def test_refresh_token_hash_has_expected_length():
    token = generate_refresh_token()

    digest = hash_refresh_token(token)

    assert len(digest) == 64
    assert re.fullmatch(r"[a-f0-9]{64}", digest)


def test_refresh_token_hash_matches_sha256():
    token = generate_refresh_token()

    expected = sha256(
        token.encode("ascii")
    ).hexdigest()

    assert hash_refresh_token(token) == expected


def test_hashing_is_deterministic():
    token = generate_refresh_token()

    assert (
        hash_refresh_token(token)
        == hash_refresh_token(token)
    )


def test_different_tokens_have_different_hashes():
    first = generate_refresh_token()
    second = generate_refresh_token()

    assert (
        hash_refresh_token(first)
        != hash_refresh_token(second)
    )


def test_hash_does_not_equal_raw_token():
    token = generate_refresh_token()

    assert hash_refresh_token(token) != token


@pytest.mark.parametrize(
    "invalid_token",
    [
        None,
        123,
        b"a" * 43,
        "",
        "a" * 42,
        "a" * 44,
        "a" * 42 + " ",
        "a" * 42 + "\n",
        "a" * 42 + "+",
        "a" * 42 + "/",
        "a" * 42 + "=",
        "a" * 42 + "é",
        "a" * 10000,
    ],
)
def test_invalid_refresh_token_rejected(invalid_token):
    assert not is_valid_refresh_token(invalid_token)

    with pytest.raises(
        ValueError,
        match="Invalid refresh token",
    ):
        hash_refresh_token(invalid_token)