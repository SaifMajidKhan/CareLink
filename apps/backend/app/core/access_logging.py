
import logging


class QueryStringRedactionFilter(logging.Filter):
    """Remove query strings from Uvicorn access records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name != "uvicorn.access":
            return True

        arguments = record.args

        if (
            isinstance(arguments, tuple)
            and len(arguments) == 5
            and isinstance(arguments[2], str)
        ):
            client, method, target, version, status = (
                arguments
            )

            target = target.split("?", 1)[0]

            record.args = (
                client,
                method,
                target,
                version,
                status,
            )

        return True


def configure_access_logging() -> None:
    logger = logging.getLogger("uvicorn.access")

    if not any(
        isinstance(
            existing,
            QueryStringRedactionFilter,
        )
        for existing in logger.filters
    ):
        logger.addFilter(
            QueryStringRedactionFilter()
        )

def configure_outbound_http_logging() -> None:
    """Suppress routine outbound HTTP credential logging."""

    logging.getLogger("httpx").setLevel(
        logging.WARNING
    )

    logging.getLogger("httpcore").setLevel(
        logging.WARNING
    )