import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app.database import DATABASE_URL
from app.models import Base
import app.models  # Ensure all model classes are registered


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_migration_url():
    """
    Use the dedicated test database only when explicitly requested.
    Otherwise preserve the normal development database configuration.
    """

    if os.getenv("CARELINK_TEST_MIGRATIONS") == "1":
        test_url = DATABASE_URL.set(database="carelink_test_db")

        if test_url.database != "carelink_test_db":
            raise RuntimeError("Unsafe test database configuration")

        return test_url

    return DATABASE_URL


def run_migrations_offline() -> None:
    """Run migrations without creating a database connection."""

    migration_url = get_migration_url()

    context.configure(
        url=migration_url.render_as_string(
            hide_password=False
        ),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using the selected database connection."""

    migration_url = get_migration_url()

    migration_engine = create_engine(
        migration_url,
        pool_pre_ping=True,
    )

    try:
        with migration_engine.connect() as connection:

            if os.getenv("CARELINK_TEST_MIGRATIONS") == "1":
                actual_database = connection.exec_driver_sql(
                    "SELECT current_database()"
                ).scalar_one()

                if actual_database != "carelink_test_db":
                    raise RuntimeError(
                        "Refusing to migrate a non-test database"
                    )

                # End the transaction started by the verification query.
                connection.rollback()

            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()

            # Persist migrations even when an earlier operation
            # caused SQLAlchemy to begin a transaction.
            connection.commit()

    finally:
        migration_engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()