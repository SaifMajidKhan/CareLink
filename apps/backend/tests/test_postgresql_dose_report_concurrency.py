from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.models import (
    AdherenceEvent,
    AuditLog,
    DoseReportRevision,
    Medication,
    User,
    UserRole,
)
from app.schemas.dose_report import DoseReportCreate
from app.schemas.grouped_schedule import GroupedScheduleCreate
from app.services.dose_report_service import (
    ReportRequestConflictError,
    ReportVersionConflictError,
    save_dose_report,
)
from app.services.grouped_schedule_service import (
    create_grouped_schedule,
)

from tests.test_postgresql_integration import pg_engine


pytestmark = pytest.mark.postgresql


@pytest.fixture
def report_db(pg_engine):
    patient_id = uuid4()
    today = datetime.now(timezone.utc).date()

    try:
        with Session(pg_engine) as db:
            db.add(
                User(
                    id=patient_id,
                    full_name="Synthetic Patient",
                    email=f"{patient_id}@example.com",
                    password_hash="synthetic-test-hash",
                    role=UserRole.PATIENT,
                )
            )

            db.commit()

            group_ids = []

            for number in range(2):
                group = create_grouped_schedule(
                    db,
                    patient_id,
                    GroupedScheduleCreate(
                        name=f"Synthetic Medication {number}",
                        instructions="Synthetic instructions",
                        times=["00:00"],
                        start=today,
                        timezone="UTC",
                    ),
                )

                group_ids.append(group.id)

        yield pg_engine, patient_id, group_ids, today

    finally:
        with Session(pg_engine) as db:
            db.execute(
                delete(AuditLog).where(
                    AuditLog.actor_user_id == patient_id
                )
            )

            db.execute(
                delete(DoseReportRevision).where(
                    DoseReportRevision.patient_id == patient_id
                )
            )

            db.execute(
                delete(Medication).where(
                    Medication.patient_id == patient_id
                )
            )

            db.execute(
                delete(User).where(
                    User.id == patient_id
                )
            )

            db.commit()


def make_report(
    group_id,
    day,
    *,
    request_id=None,
    expected_version=0,
    outcome="skipped",
    reason="Synthetic skipped dose",
):
    now = datetime.now(timezone.utc)

    return DoseReportCreate(
        request_id=request_id or uuid4().hex,
        schedule_id=group_id,
        day=day,
        time="00:00",
        outcome=outcome,
        taken_at=now if outcome == "taken" else None,
        recorded_at=now,
        approximate=False,
        expected_version=expected_version,
        reason=reason,
    )


def run_concurrently(
    engine,
    patient_id,
    reports,
):
    barrier = Barrier(len(reports))

    def execute(data):
        with Session(engine) as db:
            db.execute(
                text("SET LOCAL statement_timeout = '15s'")
            )

            barrier.wait(timeout=15)

            try:
                result = save_dose_report(
                    db,
                    patient_id,
                    data,
                )

                return "accepted", result

            except ReportRequestConflictError:
                db.rollback()
                return "request_conflict", None

            except ReportVersionConflictError:
                db.rollback()
                return "version_conflict", None

    with ThreadPoolExecutor(
        max_workers=len(reports)
    ) as executor:
        futures = [
            executor.submit(execute, report)
            for report in reports
        ]

        return [
            future.result(timeout=40)
            for future in futures
        ]


def database_counts(engine, patient_id):
    with Session(engine) as db:
        events = db.scalar(
            select(func.count())
            .select_from(AdherenceEvent)
            .where(
                AdherenceEvent.recorded_by_user_id
                == patient_id
            )
        )

        revisions = db.scalar(
            select(func.count())
            .select_from(DoseReportRevision)
            .where(
                DoseReportRevision.patient_id
                == patient_id
            )
        )

        return events, revisions


@pytest.mark.parametrize("workers", [2, 4])
def test_concurrent_identical_requests(
    report_db,
    workers,
):
    engine, patient_id, groups, today = report_db

    report = make_report(groups[0], today)

    results = run_concurrently(
        engine,
        patient_id,
        [report] * workers,
    )

    assert all(
        status == "accepted"
        for status, _ in results
    )

    first_response = results[0][1]

    assert all(
        response == first_response
        for _, response in results
    )

    assert database_counts(
        engine,
        patient_id,
    ) == (1, 1)


@pytest.mark.parametrize("workers", [2, 4])
def test_concurrent_distinct_requests_same_dose(
    report_db,
    workers,
):
    engine, patient_id, groups, today = report_db

    reports = [
        make_report(groups[0], today)
        for _ in range(workers)
    ]

    results = run_concurrently(
        engine,
        patient_id,
        reports,
    )

    statuses = [
        status for status, _ in results
    ]

    assert statuses.count("accepted") == 1

    assert statuses.count(
        "version_conflict"
    ) == workers - 1

    assert database_counts(
        engine,
        patient_id,
    ) == (1, 1)


@pytest.mark.parametrize("workers", [2, 4])
def test_concurrent_report_corrections(
    report_db,
    workers,
):
    engine, patient_id, groups, today = report_db

    with Session(engine) as db:
        save_dose_report(
            db,
            patient_id,
            make_report(groups[0], today),
        )

    corrections = [
        make_report(
            groups[0],
            today,
            expected_version=1,
            outcome="taken",
            reason=f"Synthetic correction {index}",
        )
        for index in range(workers)
    ]

    results = run_concurrently(
        engine,
        patient_id,
        corrections,
    )

    statuses = [
        status for status, _ in results
    ]

    assert statuses.count("accepted") == 1

    assert statuses.count(
        "version_conflict"
    ) == workers - 1

    assert database_counts(
        engine,
        patient_id,
    ) == (1, 2)

    with Session(engine) as db:
        versions = db.scalars(
            select(DoseReportRevision.version)
            .where(
                DoseReportRevision.patient_id
                == patient_id
            )
            .order_by(DoseReportRevision.version)
        ).all()

        assert versions == [1, 2]


def test_concurrent_request_id_reuse_across_groups(
    report_db,
):
    engine, patient_id, groups, today = report_db

    request_id = uuid4().hex

    reports = [
        make_report(
            group_id,
            today,
            request_id=request_id,
        )
        for group_id in groups
    ]

    results = run_concurrently(
        engine,
        patient_id,
        reports,
    )

    statuses = sorted(
        status for status, _ in results
    )

    assert statuses == [
        "accepted",
        "request_conflict",
    ]

    assert database_counts(
        engine,
        patient_id,
    ) == (1, 1)


def test_independent_doses_can_both_succeed(
    report_db,
):
    engine, patient_id, groups, today = report_db

    reports = [
        make_report(group_id, today)
        for group_id in groups
    ]

    results = run_concurrently(
        engine,
        patient_id,
        reports,
    )

    assert all(
        status == "accepted"
        for status, _ in results
    )

    assert database_counts(
        engine,
        patient_id,
    ) == (2, 2)