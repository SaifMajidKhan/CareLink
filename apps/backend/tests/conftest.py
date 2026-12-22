import pytest


@pytest.fixture(autouse=True)
def isolated_auth_rate_limit_database(
    monkeypatch,
    tmp_path,
):
    from threading import Lock

    from sqlalchemy import URL, create_engine
    from sqlalchemy.orm import sessionmaker

    from app.core import rate_limit_route
    from app.services import rate_limit_maintenance
    from app.core.rate_limit_config import (
        RateLimitOperation,
    )
    from app.models import AuthRateLimitBucket

    # Compatibility tests should not accidentally
    # exhaust authentication request allowances.
    # Dedicated rate limit tests override these.
    for operation in RateLimitOperation:
        monkeypatch.setenv(
            (
                "AUTH_RATE_LIMIT_"
                + operation.value.upper()
            ),
            "10000",
        )

    monkeypatch.setenv(
        "AUTH_RATE_LIMIT_LOGIN_ACCOUNT",
        "10000",
    )

    database_url = URL.create(
        "sqlite",
        database=str(
            tmp_path / "auth_rate_limits.db"
        ),
    )

    engine = create_engine(
        database_url,
        connect_args={
            "check_same_thread": False,
        },
    )

    TestSession = sessionmaker(bind=engine)

    initialization_lock = Lock()

    initialized = False

    def session_factory():
        nonlocal initialized

        with initialization_lock:
            if not initialized:
                AuthRateLimitBucket.__table__.create(
                    engine
                )

                initialized = True

        return TestSession()

    monkeypatch.setattr(
        rate_limit_route,
        "SessionLocal",
        session_factory,
    )

    monkeypatch.setattr(
    rate_limit_maintenance,
    "SessionLocal",
    session_factory,
    )

    try:
        yield

    finally:
        engine.dispose()