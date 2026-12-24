# CareLink Caregiver Connections and Consent

## Architecture

The unified connection API uses the existing
patient_caregivers relationship table.

Legacy caregiver invitations and unified
caregiver-initiated requests share the same
persistent relationship and authorization system.

## Unified endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /connections | List participant relationships |
| POST | /connections | Request patient access |
| POST | /connections/{connection_id} | Apply a consent decision |

## Connection requests

Caregivers may submit a patient UUID directly or
use the CareLink QR identifier format:

carelink:patient:<patient-uuid>

Requests begin in the pending state and grant
no access to patient medical information.

## Consent states

| Database status | Unified API state |
|---|---|
| pending | pending |
| accepted | active |
| declined | declined |
| revoked | removed |

## Consent actions

- accept: accept a pending incoming request
- decline: decline a pending incoming request
- remove: patient revokes access
- leave: caregiver terminates the connection

Only the intended recipient can approve or
decline an invitation.

The initiator cannot approve their own request.

## Authorization

Accepted consent, correct account roles and
active accounts are required for caregiver
access to patient medical information.

Caregivers cannot modify patient medications
or submit patient dose reports.

Subsequent authorization checks deny access
after consent has been revoked.

Medical history remains available to its owner.

## Privacy

Patient names are not disclosed to caregivers
through pending, declined or removed connections.

Previously viewed information cannot be recalled.

Responses do not expose account passwords,
password hashes or unnecessary email addresses.

## Rate limiting

Connection requests use persistent account-based
rate limiting with an atomic database upsert.

The default allowance is 10 requests per minute.

Configuration:

AUTH_RATE_LIMIT_CONNECTION_REQUEST=10

Both invitation APIs use the same account quota.

Account identifiers are HMAC-fingerprinted.

Consent removal and caregiver departure are
not restricted by the invitation quota.

## Concurrency

PostgreSQL uniqueness constraints and row locks
protect relationship creation and consent transitions.

Reinvitation replaces the previous invitation
identifier to prevent stale approvals.

## Auditing

Connection creation and consent decisions are
recorded in the existing audit log.

## Client integration notes

Clients should inspect initiated_by to determine
which participant may accept or decline a request.

The caregiver_clinic_name field remains nullable
until caregiver profile integration is implemented.

Coordinator assignment and authorization are
separate from caregiver consent.

## Database revisions

- f73b5c9d104e: connection invitation initiator
- a84c6d2e105f: connection request rate limiting