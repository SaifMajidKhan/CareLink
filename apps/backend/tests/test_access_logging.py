
import logging

from app.core.access_logging import (
    QueryStringRedactionFilter,
    configure_access_logging,
)


def make_record(
    target,
    logger_name="uvicorn.access",
):
    return logging.LogRecord(
        name=logger_name,
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='%s - "%s %s HTTP/%s" %d',
        args=(
            "127.0.0.1:12345",
            "GET",
            target,
            "1.1",
            303,
        ),
        exc_info=None,
    )


def test_callback_credentials_removed():
    record = make_record(
        "/auth/social/google/callback"
        "?state=secret-state&code=secret-code"
    )

    assert QueryStringRedactionFilter().filter(
        record
    )

    message = record.getMessage()

    assert "secret-state" not in message
    assert "secret-code" not in message

    assert (
        "/auth/social/google/callback"
        in message
    )

    assert "303" in message


def test_health_query_parameters_removed():
    record = make_record(
        "/analytics/adherence"
        "?start_date=2026-01-01"
    )

    QueryStringRedactionFilter().filter(record)

    assert "2026-01-01" not in record.getMessage()


def test_path_without_query_unchanged():
    record = make_record("/health")

    before = record.getMessage()

    QueryStringRedactionFilter().filter(record)

    assert record.getMessage() == before


def test_other_logger_unchanged():
    record = make_record(
        "/example?value=test",
        logger_name="other.logger",
    )

    before = record.getMessage()

    QueryStringRedactionFilter().filter(record)

    assert record.getMessage() == before


def test_unexpected_record_format():
    record = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Synthetic message",
        args=(),
        exc_info=None,
    )

    assert QueryStringRedactionFilter().filter(
        record
    )

    assert record.getMessage() == (
        "Synthetic message"
    )


def test_configuration_is_idempotent():
    logger = logging.getLogger("uvicorn.access")

    configure_access_logging()
    configure_access_logging()

    filters = [
        existing
        for existing in logger.filters
        if isinstance(
            existing,
            QueryStringRedactionFilter,
        )
    ]

    assert len(filters) == 1
