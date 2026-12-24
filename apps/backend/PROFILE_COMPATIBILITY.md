# CareLink Profile and Account Lifecycle

## Overview

CareLink provides unified profile management, consent-based patient
profile access, caregiver clinic information, account deletion and a
public privacy information page.

Existing legacy authentication responses remain compatible.

## API Endpoints

| Method | Path | Authentication |
|--------|------|----------------|
| GET | /me | Required |
| PUT | /me | Required |
| GET | /me/caregiver-profile | Caregiver |
| PUT | /me/caregiver-profile | Caregiver |
| GET | /patients/{patient_id}/profile | Patient or authorized caregiver |
| GET | /me/delete-summary | Patient or caregiver |
| POST | /me/delete | Patient or caregiver |
| GET | /privacy | Public |

The privacy page is excluded from OpenAPI.

## Profile Updates

Supported patient conditions:

- Unspecified
- Hypertension
- Diabetes
- Both

Profile updates do not allow role changes, password hash changes,
email reassignment or account activation changes.

Caregiver clinic names are available through the caregiver profile
endpoint and compatible connection responses.

## Patient Profile Access

Shared patient profiles require an active approved connection.

Unauthorized users cannot retrieve another patient's profile.

Shared responses exclude account credentials and email addresses.

## Account Deletion

Account deletion requires valid authentication and the explicit
confirmation value DELETE.

Deletion removes the account and associated application records
through transactional cleanup and database cascade constraints.

All authentication sessions associated with the deleted account
become unavailable.

Deleting a caregiver does not delete another patient's medical
records. Historical recorder attribution may become null.

Existing backups and temporary security rate-limit records are
subject to their separate expiration procedures.

## Concurrency

Account deletion, authentication refresh and profile updates use
account-level database row locking.

Social handoff exchange follows account-first lock ordering.

Shared patient access acquires account locks in deterministic order
to coordinate with account deletion.

PostgreSQL concurrency tests cover the selected transaction races
and rollback behavior.

Additional cross-module lifecycle testing remains part of final
backend acceptance.

## Future Module Integration

Deletion summaries currently reserve counts for health readings
and caregiver notes. Those counts and related cleanup behavior
must be connected when these modules are integrated.

The privacy information page must also be updated to reflect
the completed application data-processing behavior.

## Database Migrations

- b95d7e3f206a: Unified profile fields
- c06e8f4a317b: Nullable historical adherence recorder attribution

## Client Compatibility

The unified profile and account deletion contracts align with
the existing Flutter application.

Consent-based patient profile access supports the Angular
caregiver dashboard.

Legacy authentication and medication endpoints remain preserved.