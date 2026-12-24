
import pytest

from app.core.cors import (
    get_allowed_origins,
    validate_origin,
    CORS_ALLOWED_METHODS,
    CORS_ALLOWED_HEADERS,
    CORS_MAX_AGE,
)


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:4200",
        "http://127.0.0.1:4200",
        "https://carelink.example.com",
        "https://portal.example.com:8443",
        "http://localhost:3000",
    ],
)
def test_valid_origin(origin):
    assert validate_origin(origin) == origin


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "*",
        "null",
        "https://*.example.com",
        "ftp://example.com",
        "localhost:4200",
        "https://example.com/",
        "https://example.com/dashboard",
        "https://example.com?test=1",
        "https://example.com#section",
        "https://user@example.com",
        "https://user:password@example.com",
        "https://",
        "https://example.com:abc",
        "https://example.com:99999",
        "https://example.com:0",
        "https://example.com:443",
        "http://example.com:80",
        "https://example .com",
        "https://example.com\\path",
        "https://example.com:",
        "HTTPS://example.com",
    ],
)
def test_invalid_origin(origin):
    with pytest.raises(RuntimeError):
        validate_origin(origin)


def test_missing_configuration_denies_origins(
    monkeypatch,
):
    monkeypatch.delenv(
        "CORS_ALLOWED_ORIGINS",
        raising=False,
    )

    assert get_allowed_origins() == []


@pytest.mark.parametrize(
    "value",
    ["", "   "],
)
def test_empty_configuration_denies_origins(
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        value,
    )

    assert get_allowed_origins() == []


def test_multiple_origins(monkeypatch):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:4200,"
        "https://carelink.example.com",
    )

    assert get_allowed_origins() == [
        "http://localhost:4200",
        "https://carelink.example.com",
    ]


def test_duplicate_origins_removed(monkeypatch):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:4200,"
        "http://localhost:4200",
    )

    assert get_allowed_origins() == [
        "http://localhost:4200",
    ]


def test_surrounding_whitespace_removed(
    monkeypatch,
):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        " http://localhost:4200 , "
        "https://carelink.example.com ",
    )

    assert get_allowed_origins() == [
        "http://localhost:4200",
        "https://carelink.example.com",
    ]


@pytest.mark.parametrize(
    "value",
    [
        "http://localhost:4200,*",
        "http://localhost:4200,",
        ",http://localhost:4200",
        "http://localhost:4200,,"
        "https://carelink.example.com",
    ],
)
def test_invalid_allowlist_rejected(
    monkeypatch,
    value,
):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        value,
    )

    with pytest.raises(RuntimeError):
        get_allowed_origins()


def test_allowed_methods_are_restricted():
    assert set(CORS_ALLOWED_METHODS) == {
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
    }


def test_allowed_headers_are_restricted():
    assert set(CORS_ALLOWED_HEADERS) == {
        "Authorization",
        "Content-Type",
    }


def test_preflight_cache_duration():
    assert CORS_MAX_AGE == 600
