
from sqlalchemy import create_engine, inspect, text

from app.database import DATABASE_URL


DATABASES = [
    "carelink_db",
    "carelink_test_db",
]


def inspect_database(database_name):
    engine = create_engine(
        DATABASE_URL.set(database=database_name),
        pool_pre_ping=True,
    )

    try:
        with engine.connect() as connection:
            connection.execute(
                text("SET TRANSACTION READ ONLY")
            )

            actual_database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if actual_database != database_name:
                raise RuntimeError(
                    "Unexpected database connection"
                )

            print("\n" + "=" * 60)
            print(f"DATABASE: {actual_database}")
            print("=" * 60)

            inspector = inspect(connection)

            revision = connection.execute(
                text(
                    "SELECT version_num "
                    "FROM alembic_version"
                )
            ).scalar_one()

            print(f"\nAlembic revision: {revision}")

            print("\nRelationship columns:")

            for column in inspector.get_columns(
                "patient_caregivers"
            ):
                print(
                    f"  {column['name']}: "
                    f"{column['type']} | "
                    f"nullable={column['nullable']}"
                )

            total = connection.execute(
                text(
                    "SELECT COUNT(*) "
                    "FROM patient_caregivers"
                )
            ).scalar_one()

            print(f"\nTotal relationships: {total}")

            print("\nRelationship state distribution:")

            rows = connection.execute(
                text("""
                    SELECT
                        COALESCE(status, 'NULL') AS status,
                        is_active,
                        COUNT(*) AS total
                    FROM patient_caregivers
                    GROUP BY status, is_active
                    ORDER BY status, is_active
                """)
            ).mappings().all()

            if not rows:
                print("  No relationship records found.")

            for row in rows:
                print(
                    f"  Status: {row['status']} | "
                    f"Active: {row['is_active']} | "
                    f"Count: {row['total']}"
                )

            counts = connection.execute(
                text("""
                    SELECT
                        COUNT(*) FILTER (
                            WHERE status IS NULL
                              AND is_active IS TRUE
                        ) AS legacy_active,

                        COUNT(*) FILTER (
                            WHERE status IS NULL
                              AND is_active IS FALSE
                        ) AS legacy_inactive,

                        COUNT(*) FILTER (
                            WHERE status = 'accepted'
                              AND is_active IS FALSE
                        ) AS accepted_inactive,

                        COUNT(*) FILTER (
                            WHERE status IN (
                                'pending',
                                'declined',
                                'revoked'
                            )
                            AND is_active IS TRUE
                        ) AS nonaccepted_active,

                        COUNT(*) FILTER (
                            WHERE status = 'accepted'
                              AND responded_at IS NULL
                        ) AS accepted_without_response

                    FROM patient_caregivers
                """)
            ).mappings().one()

            print("\nMigration impact:")

            print(
                "  Legacy active -> pending: "
                f"{counts['legacy_active']}"
            )

            print(
                "  Legacy inactive -> revoked: "
                f"{counts['legacy_inactive']}"
            )

            print("\nPotential inconsistencies:")

            print(
                "  Accepted but inactive: "
                f"{counts['accepted_inactive']}"
            )

            print(
                "  Nonaccepted but active: "
                f"{counts['nonaccepted_active']}"
            )

            print(
                "  Accepted without response timestamp: "
                f"{counts['accepted_without_response']}"
            )

            print("\nExisting check constraints:")

            for constraint in inspector.get_check_constraints(
                "patient_caregivers"
            ):
                print(
                    f"  {constraint['name']}: "
                    f"{constraint['sqltext']}"
                )

            print("\nInbound foreign keys:")

            inbound_count = 0

            for table_name in inspector.get_table_names():
                for foreign_key in inspector.get_foreign_keys(
                    table_name
                ):
                    if (
                        foreign_key["referred_table"]
                        == "patient_caregivers"
                    ):
                        inbound_count += 1

                        print(
                            f"  {table_name}: "
                            f"{foreign_key['name']}"
                        )

            if inbound_count == 0:
                print(
                    "  No inbound foreign keys found "
                    "in the inspected schema."
                )

            print("\nInspection completed successfully.")
            print("No database records were modified.")

    finally:
        engine.dispose()


if __name__ == "__main__":
    for database_name in DATABASES:
        inspect_database(database_name)
