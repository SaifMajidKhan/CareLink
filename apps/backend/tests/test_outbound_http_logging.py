
import logging

import httpx
import pytest

from app.core.access_logging import (
    configure_outbound_http_logging,
)


@pytest.fixture
def preserve_logging_levels():
    names = ("httpx", "httpcore")

    levels = {
        name: logging.getLogger(name).level
        for name in names
    }

    try:
        yield

    finally:
        for name, level in levels.items():
            logging.getLogger(name).setLevel(level)


@pytest.mark.parametrize(
    "name",
    ["httpx", "httpcore"],
)
def test_logging_configuration(
    preserve_logging_levels,
    name,
):
    configure_outbound_http_logging()

    assert (
        logging.getLogger(name).level
        == logging.WARNING
    )


def test_http_request_credentials_not_logged(
    preserve_logging_levels,
    caplog,
):
    caplog.set_level(logging.INFO)

    configure_outbound_http_logging()

    secret = "synthetic-private-credential"

    transport = httpx.MockTransport(
        lambda request: httpx.Response(200)
    )

    with httpx.Client(
        transport=transport
    ) as client:
        response = client.get(
            "https://graph.facebook.com/v99.0/debug_token",
            params={"input_token": secret},
        )

    assert response.status_code == 200
    assert secret not in caplog.text

    assert not any(
        record.name == "httpx"
        and record.levelno == logging.INFO
        for record in caplog.records
    )


def test_warning_logs_remain_available(
    preserve_logging_levels,
    caplog,
):
    configure_outbound_http_logging()

    with caplog.at_level(logging.WARNING):
        logging.getLogger("httpx").warning(
            "Synthetic provider warning"
        )

    assert (
        "Synthetic provider warning"
        in caplog.text
    )


def test_configuration_is_repeatable(
    preserve_logging_levels,
):
    for _ in range(5):
        configure_outbound_http_logging()

    assert logging.getLogger("httpx").level == logging.WARNING

    assert logging.getLogger("httpcore").level == logging.WARNING
