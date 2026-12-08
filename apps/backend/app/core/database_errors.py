
import sqlite3

from sqlalchemy.exc import IntegrityError


def is_unique_constraint_violation(
    error: IntegrityError,
    *,
    constraint_name: str,
    sqlite_columns: tuple[str, ...],
) -> bool:
    """
    Identify a specific unique constraint violation.

    PostgreSQL uses SQLSTATE and constraint metadata.
    SQLite uses its extended error code and exact
    affected column names.
    """

    original = error.orig

    # PostgreSQL / psycopg
    sqlstate = getattr(original, "sqlstate", None)

    if sqlstate is not None:
        if sqlstate != "23505":
            return False

        diagnostic = getattr(original, "diag", None)

        actual_constraint = getattr(
            diagnostic,
            "constraint_name",
            None,
        )

        return actual_constraint == constraint_name

    # SQLite
    if isinstance(original, sqlite3.IntegrityError):
        error_code = getattr(
            original,
            "sqlite_errorcode",
            None,
        )

        if error_code != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            return False

        expected_message = (
            "UNIQUE constraint failed: "
            + ", ".join(sqlite_columns)
        )

        return str(original) == expected_message

    return False
