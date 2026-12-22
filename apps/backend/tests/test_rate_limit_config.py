import pytest

from app.core.rate_limit_config import (
    DEFAULT_LIMITS,
    RATE_LIMIT_WINDOW_SECONDS,
    RateLimitOperation,
    get_rate_limit,
    get_rate_limit_secret,
)


@pytest.mark.parametrize(
    "operation",
    list(RateLimitOperation),
)
def test_default_limits(
    monkeypatch,
    operation,
):
    variable = (
        f"AUTH_RATE_LIMIT_{operation.value.upper()}"
    )

    monkeypatch.delenv(
        variable,
        raising=False,
    )

    assert get_rate_limit(operation) == (
        DEFAULT_LIMITS[operation]
    )


@pytest.mark.parametrize(
    "value",
    ["1", "5", "100", "10000"],
)
def test_configured_limits(
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN",
        value,
    )

    assert get_rate_limit(
        RateLimitOperation.LOGIN
    ) == int(value)


@pytest.mark.parametrize(
    "value",
    ["0", "-1", "10001", "", "abc", "1.5"],
)
def test_invalid_limits(
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN",
        value,
    )

    with pytest.raises(RuntimeError):
        get_rate_limit(
            RateLimitOperation.LOGIN
        )


def test_window_duration():
    assert RATE_LIMIT_WINDOW_SECONDS == 60


def test_rate_limit_secret(monkeypatch):
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "synthetic-test-secret",
    )

    assert get_rate_limit_secret() == (
        b"synthetic-test-secret"
    )


@pytest.mark.parametrize(
    "secret",
    ["", "   ", None],
)
def test_missing_secret(
    monkeypatch,
    secret,
):
    if secret is None:
        monkeypatch.delenv(
            "JWT_SECRET_KEY",
            raising=False,
        )
    else:
        monkeypatch.setenv(
            "JWT_SECRET_KEY",
            secret,
        )

    with pytest.raises(RuntimeError):
        get_rate_limit_secret()