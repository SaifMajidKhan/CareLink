import hashlib
import json

from datetime import (
    date,
    datetime,
    time,
    timedelta,
    timezone,
)
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.schedule_time import occurrence_utc
from app.models import (
    AdherenceEvent,
    AdherenceStatus,
    DoseReportRevision,
    Medication,
    MedicationSchedule,
)
from app.schemas.dose_report import (
    DoseReportCreate,
    DoseReportRead,
    ScheduledDoseRead,
    ReportingSummary,
)
from app.services.audit_service import record_audit_event
from app.services.grouped_schedule_service import (
    get_owned_group_for_update,
)


class ReportScheduleNotFoundError(Exception):
    pass


class InvalidReportOccurrenceError(Exception):
    pass


class ReportVersionConflictError(Exception):
    pass


class ReportRequestConflictError(Exception):
    pass


class InvalidReportDateRangeError(Exception):
    pass


def utc(value: datetime) -> datetime:
    """Normalize PostgreSQL and SQLite timestamps."""

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def request_digest(data: DoseReportCreate) -> str:
    """Fingerprint normalized request content."""

    serialized = json.dumps(
        data.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def find_request(
    db: Session,
    patient_id: UUID,
    request_id: str,
):
    return db.scalar(
        select(DoseReportRevision).where(
            DoseReportRevision.patient_id == patient_id,
            DoseReportRevision.request_id == request_id,
        )
    )


def replay_report(
    revision: DoseReportRevision,
    digest: str,
) -> DoseReportRead:

    if revision.request_digest != digest:
        raise ReportRequestConflictError()

    return DoseReportRead.model_validate(
        revision.response
    )


def latest_revision(
    db: Session,
    event_id: UUID,
):
    return db.scalar(
        select(DoseReportRevision)
        .where(
            DoseReportRevision.event_id == event_id
        )
        .order_by(
            DoseReportRevision.version.desc()
        )
        .limit(1)
    )


def legacy_report(
    event: AdherenceEvent,
    medication: Medication,
    schedule: MedicationSchedule,
    day: date,
) -> DoseReportRead:
    """Represent existing events without inventing taken times."""

    recorded = utc(event.recorded_at)

    return DoseReportRead(
        id=event.id,
        version=1,
        request_id=None,
        schedule_id=medication.id,
        day=day,
        time=schedule.scheduled_time.strftime("%H:%M"),
        outcome=event.status.value,
        taken_at=None,
        recorded_at=recorded,
        received_at=recorded,
        approximate=False,
        expected_version=0,
        reason=event.notes or "",
    )


def save_dose_report(
    db: Session,
    patient_id: UUID,
    data: DoseReportCreate,
) -> DoseReportRead:

    digest = request_digest(data)

    previous = find_request(
        db,
        patient_id,
        data.request_id,
    )

    if previous is not None:
        return replay_report(previous, digest)

    # Serialize report creation, corrections and deletion
    # against the same medication-level lock.
    medication = get_owned_group_for_update(
        db,
        patient_id,
        data.schedule_id,
    )

    if medication is None:
        raise ReportScheduleNotFoundError()

    # Another transaction may have accepted the request
    # while this transaction waited for the lock.
    previous = find_request(
        db,
        patient_id,
        data.request_id,
    )

    if previous is not None:
        return replay_report(previous, digest)

    scheduled_time = time.fromisoformat(data.time)

    schedule = next(
        (
            item
            for item in medication.schedules
            if item.scheduled_time == scheduled_time
        ),
        None,
    )

    if schedule is None:
        raise InvalidReportOccurrenceError()

    if (
        data.day < schedule.start_date
        or (
            schedule.end_date is not None
            and data.day > schedule.end_date
        )
    ):
        raise InvalidReportOccurrenceError()

    if (
        schedule.days_of_week
        and data.day.weekday() not in schedule.days_of_week
    ):
        raise InvalidReportOccurrenceError()

    occurrence = occurrence_utc(
        data.day,
        schedule.scheduled_time,
        schedule.timezone_name,
    )

    now = datetime.now(timezone.utc)

    if occurrence > now:
        raise InvalidReportOccurrenceError()

    for deactivated_at in (
        medication.deactivated_at,
        schedule.deactivated_at,
    ):
        if (
            deactivated_at is not None
            and occurrence >= utc(deactivated_at)
        ):
            raise InvalidReportOccurrenceError()

    if (
        not medication.is_active
        and medication.deactivated_at is None
    ) or (
        not schedule.is_active
        and schedule.deactivated_at is None
    ):
        raise InvalidReportOccurrenceError()

    event = db.scalar(
        select(AdherenceEvent).where(
            AdherenceEvent.schedule_id == schedule.id,
            AdherenceEvent.scheduled_for == occurrence,
        )
    )

    revision = (
        latest_revision(db, event.id)
        if event is not None
        else None
    )

    current_version = (
        revision.version
        if revision is not None
        else (1 if event is not None else 0)
    )

    if data.expected_version != current_version:
        raise ReportVersionConflictError()

    try:
        if event is None:
            event = AdherenceEvent(
                schedule_id=schedule.id,
                recorded_by_user_id=patient_id,
                scheduled_for=occurrence,
                status=AdherenceStatus(data.outcome),
                notes=data.reason or None,
                recorded_at=now,
            )

            db.add(event)
            db.flush()

        else:
            # Preserve legacy event content before its
            # first unified correction.
            if revision is None:
                previous_report = legacy_report(
                    event,
                    medication,
                    schedule,
                    data.day,
                )

                db.add(
                    DoseReportRevision(
                        patient_id=patient_id,
                        event_id=event.id,
                        version=1,
                        request_id=None,
                        request_digest=None,
                        response=previous_report.model_dump(
                            mode="json"
                        ),
                    )
                )

            event.status = AdherenceStatus(
                data.outcome
            )

            event.notes = data.reason or None
            event.recorded_at = now

        next_version = current_version + 1

        result = DoseReportRead(
            id=event.id,
            version=next_version,
            received_at=now,
            **data.model_dump(),
        )

        db.add(
            DoseReportRevision(
                patient_id=patient_id,
                event_id=event.id,
                version=next_version,
                request_id=data.request_id,
                request_digest=digest,
                response=result.model_dump(
                    mode="json"
                ),
            )
        )

        record_audit_event(
            db=db,
            actor_user_id=patient_id,
            action=(
                "report.created"
                if current_version == 0
                else "report.corrected"
            ),
            entity_type="adherence_event",
            entity_id=event.id,
            details={
                "previous_version": current_version,
                "version": next_version,
            },
        )

        db.commit()

        return result

    except IntegrityError:
        db.rollback()

        # Request IDs are unique per patient, including
        # across different medication groups.
        accepted = find_request(
            db,
            patient_id,
            data.request_id,
        )

        if accepted is not None:
            return replay_report(
                accepted,
                digest,
            )

        raise


def validate_date_range(
    start: date,
    end: date,
) -> None:

    if end < start:
        raise InvalidReportDateRangeError()

    if (end - start).days >= 90:
        raise InvalidReportDateRangeError()


def list_patient_doses(
    db: Session,
    patient_id: UUID,
    start: date,
    end: date,
    *,
    as_of: datetime | None = None,
) -> list[ScheduledDoseRead]:

    validate_date_range(start, end)

    now = (
        utc(as_of)
        if as_of is not None
        else datetime.now(timezone.utc)
    )

    schedules = db.execute(
        select(
            MedicationSchedule,
            Medication,
        )
        .join(
            Medication,
            MedicationSchedule.medication_id
            == Medication.id,
        )
        .where(
            Medication.patient_id == patient_id,
            Medication.is_grouped_schedule.is_(True),
            MedicationSchedule.start_date <= end,
            (
                MedicationSchedule.end_date.is_(None)
                | (
                    MedicationSchedule.end_date
                    >= start
                )
            ),
        )
    ).all()

    occurrences = []

    for schedule, medication in schedules:

        if (
            not medication.is_active
            and medication.deactivated_at is None
        ) or (
            not schedule.is_active
            and schedule.deactivated_at is None
        ):
            continue

        first = max(
            start,
            schedule.start_date,
        )

        last = min(
            end,
            schedule.end_date or end,
        )

        for offset in range(
            (last - first).days + 1
        ):
            day = first + timedelta(days=offset)

            if (
                schedule.days_of_week
                and day.weekday()
                not in schedule.days_of_week
            ):
                continue

            occurrence = occurrence_utc(
                day,
                schedule.scheduled_time,
                schedule.timezone_name,
            )

            if any(
                value is not None
                and occurrence >= utc(value)
                for value in (
                    medication.deactivated_at,
                    schedule.deactivated_at,
                )
            ):
                continue

            occurrences.append(
                (
                    schedule,
                    medication,
                    day,
                    occurrence,
                )
            )

    if not occurrences:
        return []

    schedule_ids = {
        schedule.id
        for schedule, _, _, _ in occurrences
    }

    timestamps = [
        occurrence
        for _, _, _, occurrence in occurrences
    ]

    events = db.scalars(
        select(AdherenceEvent).where(
            AdherenceEvent.schedule_id.in_(
                schedule_ids
            ),
            AdherenceEvent.scheduled_for
            >= min(timestamps),
            AdherenceEvent.scheduled_for
            <= max(timestamps),
        )
    ).all()

    event_lookup = {
        (
            event.schedule_id,
            utc(event.scheduled_for),
        ): event
        for event in events
    }

    revision_lookup = {}

    if events:
        revisions = db.scalars(
            select(DoseReportRevision)
            .where(
                DoseReportRevision.event_id.in_(
                    [event.id for event in events]
                )
            )
            .order_by(
                DoseReportRevision.version.desc()
            )
        ).all()

        for revision in revisions:
            revision_lookup.setdefault(
                revision.event_id,
                revision,
            )

    result = []

    for (
        schedule,
        medication,
        day,
        occurrence,
    ) in occurrences:

        clock = schedule.scheduled_time.strftime(
            "%H:%M"
        )

        event = event_lookup.get(
            (schedule.id, occurrence)
        )

        report = None

        if (
            event is not None
            and event.status != AdherenceStatus.UNKNOWN
        ):
            revision = revision_lookup.get(event.id)

            report = (
                DoseReportRead.model_validate(
                    revision.response
                )
                if revision is not None
                else legacy_report(
                    event,
                    medication,
                    schedule,
                    day,
                )
            )

            status = event.status.value

        elif occurrence > now:
            status = "upcoming"

        else:
            status = "not_confirmed"

        result.append(
            ScheduledDoseRead(
                key=(
                    f"{medication.id}|"
                    f"{day.isoformat()}|{clock}"
                ),
                schedule_id=medication.id,
                day=day,
                time=clock,
                name=medication.name,
                instructions=(
                    medication.instructions
                    or medication.dosage
                ),
                timezone=schedule.timezone_name,
                important=medication.is_important,
                scheduled_at=occurrence,
                report=report,
                status=report.outcome if report is not None else status,
            )
        )

    return sorted(
        result,
        key=lambda dose: (
            dose.scheduled_at,
            dose.key,
        ),
    )


def get_reporting_summary(
    db: Session,
    patient_id: UUID,
    start: date,
    end: date,
) -> ReportingSummary:

    now = datetime.now(timezone.utc)

    doses = list_patient_doses(
        db,
        patient_id,
        start,
        end,
        as_of=now,
    )

    elapsed = [
        dose
        for dose in doses
        if dose.scheduled_at <= now
    ]

    taken = sum(
        dose.status == "taken"
        for dose in elapsed
    )

    skipped = sum(
        dose.status == "skipped"
        for dose in elapsed
    )

    missed = sum(
        dose.status == "missed"
        for dose in elapsed
    )

    not_confirmed = sum(
        dose.status == "not_confirmed"
        for dose in elapsed
    )

    expected = len(elapsed)

    return ReportingSummary(
        taken=taken,
        skipped=skipped,
        missed=missed,
        not_confirmed=not_confirmed,
        expected=expected,
        reporting_coverage=(
            (taken + skipped + missed) / expected
            if expected
            else None
        ),
        received_at=now,
        ml={
            "status": "not_available",
            "reason": "ML integration pending",
        },
        definition=(
            "Elapsed scheduled doses only. "
            "Unconfirmed doses are not treated "
            "as missed or skipped."
        ),
    )