# CareLink Medication and Adherence API Compatibility

## Architecture

CareLink supports both the original nested medication APIs
and unified grouped scheduling APIs for client integration.

Grouped schedules use the existing medication and medication
schedule models rather than duplicating medication records.

## Unified endpoints

| Method | Endpoint |
|---|---|
| POST | /schedules |
| GET | /patients/{patient_id}/schedules |
| POST | /schedules/{schedule_id}/stop |
| POST | /schedules/{schedule_id}/important |
| DELETE | /schedules/{schedule_id} |
| POST | /reports |
| GET | /patients/{patient_id}/doses |
| GET | /patients/{patient_id}/summary |

## Scheduling

- Multiple daily dose times are supported.
- Scheduling uses IANA timezone identifiers.
- Local scheduled occurrences are converted to UTC.
- Historical adherence records are preserved.
- Medications with existing dose history cannot be deleted.

## Dose reporting

Patients can report taken or skipped medication doses.

A dose occurrence is identified by its grouped schedule,
local calendar date and scheduled time.

Each submission includes a client-generated request ID.

Identical retries return the previously accepted response.
Reusing a request ID with different content produces a conflict.

Report corrections require the current expected version.
Every accepted correction preserves historical revision data.

## Reporting summaries

Reporting summaries distinguish confirmed taken,
skipped and missed doses from unconfirmed occurrences.

An unconfirmed dose must not automatically be presented
as a confirmed missed dose.

The unified reporting contract is separate from the existing
analytical risk assessment contract.

ML-specific integration will be completed independently.

## Authorization

Patients can manage their own medication schedules and reports.

Caregivers can read authorized patient information only
through an active, accepted caregiver relationship.

Caregivers cannot submit or correct patient dose reports.

Authorization is enforced by the backend.

## Database integrity

Dose event uniqueness and report revision constraints
protect the consistency of persistent records.

Transactions and PostgreSQL row locking protect
concurrent report creation and correction.

## Database migration

Latest medication reporting migration:

e61a4b8c203d

## Verification

The implementation includes schema, API, legacy compatibility,
authorization, timezone, PostgreSQL and concurrency tests.