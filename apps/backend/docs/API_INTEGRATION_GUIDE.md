# CareLink — API Integration Guide

- **API version:** 0.2.0
- **Security acceptance baseline:** 51eb0a7
- **Backend branch:** saif-backend
- **Framework:** FastAPI
- **Database:** PostgreSQL
- **Authentication:** JWT Bearer
- **Intended audience:** Mobile, web and backend integration developers

## 1. API Overview

CareLink provides a REST API for medication management, adherence tracking, risk assessment, caregiver consent and caregiver alert management.

The standalone backend exposes 29 API operations, including 6 public operations and 23 authenticated operations.

### Local development URLs

| Resource | URL |
|---|---|
| Base API | http://127.0.0.1:8000 |
| Swagger UI | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |
| OpenAPI specification | http://127.0.0.1:8000/openapi.json |

A version-controlled copy of the OpenAPI specification is available in `docs/openapi.json`.

### Start the backend

From `apps/backend`, activate the Python virtual environment and execute:

```powershell
uvicorn app.main:app --reload
```

The PostgreSQL service must be running, and the backend environment configuration must be available.

## 2. Authentication and Account Roles

### 2.1 Supported roles

| Role | Responsibility |
|---|---|
| patient | Medication management, adherence recording, personal analytics and caregiver invitations |
| caregiver | Consent management, linked patient dashboards and caregiver alerts |
| coordinator | Reserved role; dedicated coordinator workflows are not implemented in this baseline |
| admin | Reserved role; dedicated administrative workflows are not implemented in this baseline |

Public registration is restricted to patient and caregiver accounts.

The client must not attempt to assign account roles through registration request fields.

### 2.2 Register a patient

**POST /auth/register**

Content-Type: application/json

```json
{
  "full_name": "Demo Patient",
  "email": "patient@example.com",
  "password": "SyntheticPassword123!"
}
```

Successful response: HTTP 201.

### 2.3 Register a caregiver

**POST /auth/register/caregiver**

Content-Type: application/json

```json
{
  "full_name": "Demo Caregiver",
  "email": "caregiver@example.com",
  "password": "SyntheticPassword123!"
}
```

Successful response: HTTP 201.

Both registration endpoints return the UserRead structure:

- id: UUID
- full_name: string
- email: string
- role: string
- is_active: boolean
- created_at: datetime

Registration does not return a JWT. The client must perform login separately.

Names are trimmed before validation and must contain between 2 and 150 characters. Passwords must contain between 8 and 128 characters.

### 2.4 Login

**POST /auth/login**

Content-Type: application/x-www-form-urlencoded

The login endpoint accepts form-encoded data, not a JSON request body.

Required fields:

- username: registered email address
- password: account password

Example form body:

```text
username=patient%40example.com&password=SyntheticPassword123%21
```

Successful response: HTTP 200.

```json
{
  "access_token": "<JWT_ACCESS_TOKEN>",
  "token_type": "bearer"
}
```

Invalid credentials return HTTP 401.

### 2.5 Authenticated requests

Every protected operation requires the following HTTP header:

```http
Authorization: Bearer <JWT_ACCESS_TOKEN>
```

The client must not place access tokens in query parameters or expose them through application logs.

### 2.6 Retrieve the authenticated account

**GET /auth/me**

Returns the current authenticated account using the UserRead response structure.

Clients should use this endpoint to determine the authenticated user's identity and role.

## 3. Complete Endpoint Reference

All path identifiers are UUID values unless otherwise specified.

### 3.1 System endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| GET | / | Public | 200 |
| GET | /health | Public | 200 |
| GET | /health/db | Public | 200 |

### 3.2 Authentication endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| POST | /auth/register | Public | 201 |
| POST | /auth/register/caregiver | Public | 201 |
| POST | /auth/login | Public | 200 |
| GET | /auth/me | Authenticated | 200 |

### 3.3 Medication endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| GET | /medications | Patient | 200 |
| POST | /medications | Patient | 201 |
| GET | /medications/{medication_id} | Patient owner | 200 |
| PATCH | /medications/{medication_id} | Patient owner | 200 |
| PATCH | /medications/{medication_id}/deactivate | Patient owner | 200 |

### 3.4 Medication schedule endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| POST | /medications/{medication_id}/schedules | Patient owner | 201 |
| GET | /medications/{medication_id}/schedules | Patient owner | 200 |

### 3.5 Adherence endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| POST | /medications/{medication_id}/schedules/{schedule_id}/events | Patient owner | 201 |
| GET | /medications/{medication_id}/schedules/{schedule_id}/events | Patient owner | 200 |

### 3.6 Analytics endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| GET | /analytics/adherence | Patient | 200 |
| GET | /analytics/risk | Patient | 200 |
| POST | /analytics/risk/evaluate-alerts | Patient | 200 |

### 3.7 Caregiver consent endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| GET | /caregivers | Patient | 200 |
| POST | /caregivers | Patient | 201 |
| DELETE | /caregivers/{caregiver_id} | Patient | 200 |
| GET | /caregivers/invitations | Caregiver | 200 |
| PATCH | /caregivers/invitations/{invitation_id}/accept | Invited caregiver | 200 |
| PATCH | /caregivers/invitations/{invitation_id}/decline | Invited caregiver | 200 |

### 3.8 Caregiver dashboard endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| GET | /caregiver-dashboard/patients/{patient_id}/adherence | Authorized caregiver | 200 |
| GET | /caregiver-dashboard/patients/{patient_id}/risk | Authorized caregiver | 200 |

### 3.9 Caregiver alert endpoints

| Method | Endpoint | Access | Success |
|---|---|---|---|
| GET | /caregiver-alerts | Caregiver | 200 |
| PATCH | /caregiver-alerts/{alert_id}/acknowledge | Authorized alert recipient | 200 |

## 4. Medication Management

### 4.1 Create medication

**POST /medications**

```json
{
  "name": "Demo Medication",
  "dosage": "10 mg",
  "condition": "Demo condition",
  "instructions": "Synthetic demonstration record",
  "start_date": "2026-12-01",
  "end_date": null
}
```

Required fields:

- name: 1–150 characters
- dosage: 1–100 characters
- start_date: YYYY-MM-DD

Optional fields:

- condition: maximum 100 characters
- instructions: maximum 500 characters
- end_date: YYYY-MM-DD or null

The end date must not precede the start date.

The authenticated patient is assigned as the medication owner automatically.

### 4.2 Medication response

MedicationRead contains:

| Field | Type |
|---|---|
| id | UUID |
| patient_id | UUID |
| name | string |
| dosage | string |
| condition | string or null |
| instructions | string or null |
| start_date | date |
| end_date | date or null |
| is_active | boolean |
| created_at | datetime |

### 4.3 Update medication

**PATCH /medications/{medication_id}**

```json
{
  "dosage": "20 mg",
  "instructions": "Updated synthetic instructions"
}
```

Only submitted fields are updated.

The name, dosage and start_date fields cannot explicitly be set to null.

Updates must preserve valid medication dates and compatibility with active schedules.

### 4.4 Deactivate medication

**PATCH /medications/{medication_id}/deactivate**

No request body is required.

Medication deactivation preserves historical records and deactivates associated schedules.

The client should refresh its medication and schedule state after a successful response.

## 5. Medication Schedules

### 5.1 Create schedule

**POST /medications/{medication_id}/schedules**

```json
{
  "scheduled_time": "08:00:00",
  "days_of_week": [],
  "start_date": "2026-12-01",
  "end_date": null
}
```

Required fields:

- scheduled_time
- start_date

Optional fields:

- days_of_week
- end_date

Weekday numbering follows Python's weekday convention:

| Value | Day |
|---|---|
| 0 | Monday |
| 1 | Tuesday |
| 2 | Wednesday |
| 3 | Thursday |
| 4 | Friday |
| 5 | Saturday |
| 6 | Sunday |

An empty weekday list represents a daily schedule.

Weekday values must be unique and within the supported range.

Schedule times must not contain timezone offsets or nonzero fractional seconds.

The schedule must remain within the medication's valid date range.

### 5.2 Schedule response

ScheduleRead contains:

- id
- medication_id
- scheduled_time
- days_of_week
- start_date
- end_date
- is_active

The client must retain the schedule ID for adherence recording.

### 5.3 Time handling

The standalone occurrence validation uses UTC-based occurrence matching.

Clients must not assume that a device's local wall-clock time automatically matches the backend schedule time.

Adherence occurrence timestamps must contain timezone information and correspond to the expected schedule occurrence after UTC normalization.

Patient-specific timezone support requires further integration design.

## 6. Adherence Recording

### 6.1 Record a dose event

**POST /medications/{medication_id}/schedules/{schedule_id}/events**

```json
{
  "scheduled_for": "2026-12-08T08:00:00Z",
  "status": "taken",
  "notes": "Synthetic demonstration event"
}
```

Required fields:

- scheduled_for: timezone-aware datetime
- status: supported adherence status

Optional field:

- notes: maximum 500 characters

Supported patient-submitted statuses:

- taken
- missed
- skipped

Although unknown exists in the internal adherence status enumeration, it is not accepted as a patient-submitted dose status.

The scheduled_for timestamp must identify a valid, non-future occurrence of the selected schedule.

A schedule occurrence can have only one recorded adherence event.

### 6.2 Adherence response

AdherenceEventRead contains:

- id
- schedule_id
- recorded_by_user_id
- scheduled_for
- status
- notes
- recorded_at

### 6.3 Retrieve dose history

**GET /medications/{medication_id}/schedules/{schedule_id}/events**

Returns an array of AdherenceEventRead objects.

The authenticated patient must own both the medication and its associated schedule.

## 7. Analytics

### 7.1 Adherence summary

**GET /analytics/adherence**

Required query parameters:

- start_date
- end_date

Example:

```text
/analytics/adherence?start_date=2026-12-01&end_date=2026-12-09
```

Returns adherence summary information for the authenticated patient.

### 7.2 Risk assessment

**GET /analytics/risk**

Returns the authenticated patient's current rule-based adherence risk assessment.

Supported risk categories include:

- low
- medium
- high
- insufficient_data

The standalone risk engine evaluates adherence behavior, observation coverage and missed-dose patterns.

Risk results are decision-support information and must not be presented as clinically validated diagnoses.

### 7.3 Evaluate caregiver alerts

**POST /analytics/risk/evaluate-alerts**

No request body is required.

Evaluates the patient's current risk assessment and generates eligible caregiver alerts.

Only authorized caregivers with active, accepted consent are eligible.

Repeated evaluations of an equivalent assessment are subject to alert deduplication.

Alert generation is explicitly triggered in the standalone backend. Automatic scheduling and external push notification delivery are not included.

## 8. Caregiver Consent

### 8.1 Send invitation

**POST /caregivers**

```json
{
  "caregiver_email": "caregiver@example.com",
  "relationship_type": "Family member"
}
```

The caregiver must already have a registered account.

The relationship_type field is optional and supports up to 50 characters.

A successful invitation creates a pending relationship.

Pending invitations do not grant access to patient information.

### 8.2 Relationship response

CaregiverLinkRead contains:

- id
- patient_id
- caregiver_id
- relationship_type
- is_active
- created_at
- status
- responded_at

The id field identifies the invitation or relationship record. It is distinct from the caregiver_id field.

### 8.3 Consent states

| Status | Active | Patient data access |
|---|---|---|
| pending | false | Denied |
| accepted | true | Permitted when all authorization conditions pass |
| declined | false | Denied |
| revoked | false | Denied |

### 8.4 Retrieve pending invitations

**GET /caregivers/invitations**

Called using the caregiver's access token.

Returns pending invitations belonging to the authenticated caregiver.

### 8.5 Accept invitation

**PATCH /caregivers/invitations/{invitation_id}/accept**

No request body is required.

Successful acceptance activates the relationship and records the consent response timestamp.

### 8.6 Decline invitation

**PATCH /caregivers/invitations/{invitation_id}/decline**

No request body is required.

The relationship remains inactive.

### 8.7 Revoke or cancel relationship

**DELETE /caregivers/{caregiver_id}**

Called by the patient.

Use the caregiver's account ID, not the invitation ID.

The relationship becomes revoked and inactive. Subsequent caregiver access is denied.

Historical records are retained.

### 8.8 Reinvitation

Eligible declined or revoked relationships can be invited again.

A reinvitation receives a new invitation identifier. Clients must refresh relationship information rather than reuse an old invitation ID.

## 9. Caregiver Dashboard

### 9.1 Linked patient adherence

**GET /caregiver-dashboard/patients/{patient_id}/adherence**

Required query parameters:

- start_date
- end_date

The supported date range is limited to 90 days inclusive.

The caregiver must have active, accepted consent from the specified patient.

### 9.2 Linked patient risk

**GET /caregiver-dashboard/patients/{patient_id}/risk**

Returns the linked patient's current risk assessment.

Access requires valid caregiver authorization.

An unauthorized or unavailable linked patient may produce HTTP 404 rather than exposing the patient's existence.

### 9.3 Authorization requirements

Caregiver access requires active accounts, correct account roles, a matching relationship, accepted consent, active relationship status and a non-null consent response timestamp.

The frontend must not treat its own cached relationship state as proof of authorization.

## 10. Caregiver Alerts

### 10.1 Retrieve alerts

**GET /caregiver-alerts**

Optional query parameter:

- unacknowledged_only: boolean, default false

Example:

```text
/caregiver-alerts?unacknowledged_only=true
```

Returns an array of alerts visible to the authenticated caregiver.

### 10.2 Alert response

CaregiverAlertRead contains:

- id
- patient_id
- caregiver_id
- severity
- title
- message
- risk_score
- is_acknowledged
- created_at
- acknowledged_at

The internal assessment fingerprint is not exposed by this response model.

### 10.3 Acknowledge alert

**PATCH /caregiver-alerts/{alert_id}/acknowledge**

No request body is required.

The alert must belong to the authenticated caregiver, and caregiver authorization must remain valid.

Acknowledgment is idempotent.

## 11. HTTP Error Handling

| Status | Meaning | Recommended client behavior |
|---|---|---|
| 200 | Successful request | Process returned data |
| 201 | Resource created | Store returned identifier and refresh state |
| 401 | Missing, invalid or expired authentication, or invalid login credentials | Request login or reauthentication as appropriate |
| 403 | Insufficient role permissions | Prevent the restricted operation |
| 404 | Resource missing or unavailable to the caller | Show a generic unavailable message |
| 409 | Duplicate record or conflicting resource state | Refresh state and explain the conflict |
| 422 | Invalid request or business validation failure | Display safe validation feedback |
| 500 | Unexpected server failure | Show a generic error |
| 503 | Service unavailable | Show temporary unavailability |

Business errors may use a string detail:

```json
{
  "detail": "Invalid email or password"
}
```

Request validation errors may use an array of validation objects.

Clients must support both formats.

Do not log complete validation responses, credentials, access tokens or sensitive patient information. Request validation responses are sanitized and contain only controlled error types, recognized locations and safe messages. Rejected input values and raw validation context are not returned.

## 12. Recommended Integration Workflows

### Patient workflow

1. Register or log in.
2. Retrieve the authenticated account.
3. Create a medication.
4. Create a medication schedule.
5. Record valid adherence events.
6. Retrieve adherence summaries.
7. Retrieve the current risk assessment.
8. Invite a registered caregiver.
9. Evaluate caregiver alerts after consent is accepted.

### Caregiver workflow

1. Register or log in.
2. Retrieve the authenticated account.
3. Retrieve pending invitations.
4. Accept or decline an invitation.
5. Retain the patient identifier from the accepted relationship.
6. Retrieve the linked patient's adherence summary.
7. Retrieve the linked patient's risk assessment.
8. Retrieve caregiver alerts.
9. Acknowledge an eligible alert.

The standalone API does not expose a dedicated caregiver endpoint for listing all previously accepted patient relationships. Persistent linked-patient discovery after a new login requires integration planning.

## 13. Angular and Flutter Integration Requirements

- Use a configurable API base URL.
- Send login requests as form-encoded data.
- Send other request bodies as JSON where required.
- Attach the Bearer token to protected requests.
- Use returned UUID identifiers without modification.
- Handle nullable response fields.
- Support empty response arrays.
- Do not assume every operation returns the same response structure.
- Refresh server state after mutations.
- Handle authentication expiration and authorization failures.
- Avoid exposing sensitive data through logs.
- Do not implement independent client-side risk scoring as a replacement for backend results.

For local Angular development, the backend CORS configuration must permit the exact frontend origin.

For Android emulator development, the host machine is commonly reachable through http://10.0.2.2:8000.

Physical devices require a reachable host address and appropriate development network configuration.

HTTPS and secure token storage are required for production deployment.

## 14. Integration Boundaries

The standalone baseline does not yet include:

- Social authentication integration.
- Prescription scanning integration.
- Trained machine learning model integration.
- Automatic external notification delivery.
- Dedicated coordinator and administrator workflows.
- Refresh-token rotation.
- Individual access-token revocation.
- Production-scale pagination.
- Complete patient-specific timezone support.

These areas must be reconciled during team integration.

## 15. Contract Maintenance

The exported OpenAPI specification is the primary machine-readable contract for declared request and response schemas.

Additional service-level validation rules and authorization requirements are documented in this guide.

Analytics response field definitions must be verified against the implementation and corresponding regression tests.

Any API changes introduced during team integration must update the relevant documentation and OpenAPI export.

Security guarantees and deployment limitations are documented separately in SECURITY_ACCEPTANCE.md.

## 16. Detailed Analytics Response Contracts

The following response structures are derived from the implemented analytics services and engines at baseline commit 51eb0a7.

These endpoints currently return dictionaries rather than explicitly declared Pydantic response models. Consequently, their complete response structures are not represented in the exported OpenAPI specification.

### 16.1 Adherence Summary Response

Applicable endpoints:

- GET /analytics/adherence
- GET /caregiver-dashboard/patients/{patient_id}/adherence

Example response using synthetic data:

```json
{
  "expected": 10,
  "taken": 6,
  "missed": 2,
  "skipped": 1,
  "unrecorded": 1,
  "adherence_rate": 60.0,
  "window_start": "2026-12-01",
  "window_end": "2026-12-09",
  "historical_accuracy_warning": null,
  "unknown_deactivation_schedules": 0
}
```

| Field | Type | Meaning |
|---|---|---|
| expected | integer | Total expected dose occurrences |
| taken | integer | Confirmed taken doses |
| missed | integer | Confirmed missed doses |
| skipped | integer | Explicitly skipped doses |
| unrecorded | integer | Expected doses without a confirmed status |
| adherence_rate | number or null | Taken doses as a percentage of expected doses |
| window_start | date string | Requested start date |
| window_end | date string | Requested end date |
| historical_accuracy_warning | string or null | Warning concerning incomplete historical lifecycle information |
| unknown_deactivation_schedules | integer | Inactive schedules without known deactivation timestamps |

Important rules:

- Both endpoints support a maximum of 90 calendar days inclusive.
- The end date cannot precede the start date.
- The start date cannot be in the future according to UTC.
- Future dose occurrences are excluded from calculations.
- Occurrences at or after schedule deactivation are excluded.
- Unrecorded doses are not automatically classified as missed.
- Adherence rate is null when no expected doses exist.
- Historical accuracy warnings should be displayed when present.

### 16.2 Risk Assessment Response

Applicable endpoints:

- GET /analytics/risk
- GET /caregiver-dashboard/patients/{patient_id}/risk

Both endpoints use the same risk assessment service.

| Field | Type | Meaning |
|---|---|---|
| risk_level | string | Final risk classification |
| risk_score | integer or null | Final score between 0 and 100 |
| base_risk_score | integer or null | Score before trend adjustment |
| trend_adjustment | integer | Additional risk points from declining adherence |
| confidence | string | Recording evidence confidence |
| trend | string | Recent adherence trend |
| trend_change_percentage_points | number or null | Difference between the two observation periods |
| reasons | array of strings | Human-readable assessment explanations |
| metrics | object | Dose counts and recording coverage |
| trend_details | object | Detailed seven-day period comparison |
| assessment_type | string | rule_based_adherence_risk |
| clinical_prediction | boolean | false |
| assessment_time | datetime string | UTC assessment timestamp |
| window_start | datetime string | Start of the rolling assessment window |
| window_end | datetime string | End of the rolling assessment window |
| unknown_deactivation_schedules | integer | Inactive schedules without known deactivation timestamps |
| historical_accuracy_warning | string or null | Historical data accuracy warning |

The assessment uses an exact rolling 14-day observation window.

Risk levels:

| Level | Score |
|---|---|
| low | 0–24 |
| medium | 25–59 |
| high | 60–100 |
| insufficient_data | null |

Confidence values:

- none
- low
- moderate
- high

Trend values:

- improving
- stable
- declining
- insufficient_data

### 16.3 Risk Metrics Object

The normal metrics object contains:

```json
{
  "expected": 10,
  "recorded": 8,
  "taken": 3,
  "missed": 4,
  "skipped": 1,
  "unrecorded": 2,
  "recording_coverage": 80.0,
  "longest_missed_streak": 3
}
```

Recording coverage is the percentage of expected doses with a recorded taken, missed or skipped status.

The longest missed streak is calculated separately for each medication schedule.

When no expected doses exist, the current implementation returns a reduced metrics object:

```json
{
  "expected": 0,
  "recorded": 0,
  "missed": 0,
  "unrecorded": 0,
  "longest_missed_streak": 0
}
```

In this case, taken, skipped and recording_coverage are absent.

Client models must accommodate these conditionally absent fields.

A null risk score represents insufficient evidence, not a score of zero.

### 16.4 Trend Details Object

The trend_details object contains:

| Field | Type |
|---|---|
| trend | string |
| change_percentage_points | number or null |
| previous_7_days | object |
| recent_7_days | object |

Each seven-day period object contains:

| Field | Type |
|---|---|
| expected | integer |
| recorded | integer |
| taken | integer |
| missed | integer |
| skipped | integer |
| unrecorded | integer |
| recording_coverage | number |
| recorded_adherence_rate | number or null |
| sufficient_data | boolean |

Each period requires at least three recorded doses and at least 50 percent recording coverage for trend comparison.

Trend classification:

- Improving: increase of at least 10 percentage points.
- Declining: decrease of at least 10 percentage points.
- Stable: change between those thresholds.
- Insufficient data: either observation period lacks sufficient evidence.

A declining trend adds 15 points to an available base risk score, subject to the maximum score of 100.

The recorded adherence rate used for trend analysis is taken divided by recorded doses. This differs from the general adherence summary, which uses taken divided by expected doses.

Clients must preserve this distinction when presenting analytics.

### 16.5 Caregiver Alert Evaluation Response

Applicable endpoint:

- POST /analytics/risk/evaluate-alerts

Example response using synthetic data:

```json
{
  "patient_id": "00000000-0000-4000-8000-000000000001",
  "risk_level": "high",
  "risk_score": 80,
  "should_alert": true,
  "caregivers_processed": 2,
  "alerts_created": 1,
  "alerts_existing": 1
}
```

| Field | Type | Meaning |
|---|---|---|
| patient_id | UUID string | Authenticated patient identifier |
| risk_level | string | Current risk classification |
| risk_score | integer or null | Current risk score |
| should_alert | boolean | Whether the risk assessment qualifies for caregiver alerts |
| caregivers_processed | integer | Number of eligible caregivers processed |
| alerts_created | integer | Newly created alerts |
| alerts_existing | integer | Existing equivalent alerts identified through deduplication |

When should_alert is false, all three counters remain zero.

When should_alert is true but no eligible caregivers exist, the counters also remain zero.

The should_alert field indicates an alert decision, not confirmation that a notification has been delivered.

Alert evaluation and its audit record are committed within the same API transaction.

### 16.6 Analytics Integration Requirements

- Represent unavailable scores and rates using null rather than zero.
- Support the reduced metrics structure returned when no expected doses exist.
- Display insufficient-data states explicitly.
- Preserve the distinction between missed, skipped and unrecorded doses.
- Display historical accuracy warnings when present.
- Use backend-provided risk classifications and explanations.
- Do not describe risk scores as clinical diagnoses or validated disease predictions.
- Distinguish recorded-dose adherence from expected-dose adherence.
- Do not interpret alert eligibility as external notification delivery.
- Revalidate these response contracts whenever analytics implementations change.

### 16.7 Implementation References

The response contracts in this section were verified against the following source files:

- app/api/analytics.py
- app/api/caregiver_dashboard.py
- app/services/analytics_service.py
- app/services/risk_service.py
- app/services/alert_generation_service.py
- app/analytics/adherence_engine.py
- app/analytics/risk_engine.py
- app/analytics/risk_assessment.py
- app/analytics/trend_engine.py

Explicit analytics response models and consistent metrics field availability are recommended improvements during team integration.
