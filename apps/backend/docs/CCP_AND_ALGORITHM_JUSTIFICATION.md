# CareLink — Complex Computing Problem and Algorithm Justification

- **Project:** CareLink – Medication Adherence & Care Coordination
- **Component:** Standalone Backend
- **Implementation baseline:** c9ded98
- **API version:** 0.2.0
- **Institution:** Riphah International University
- **Program:** BS Computer Science
- **Purpose:** Final Year Project technical justification

## 1. Problem Definition

Medication adherence management involves more than storing medication names and recording whether a patient has taken a dose.

A reliable adherence management system must determine when medication doses were expected, distinguish confirmed missed doses from unavailable observations, evaluate changing adherence patterns and coordinate access between patients and caregivers.

CareLink addresses these requirements through schedule-aware temporal reconstruction, explainable risk assessment, consent-based authorization and transactional database workflows.

The problem involves several interconnected computational and engineering challenges:

- Recurring medication schedule reconstruction.
- Temporal consistency and lifecycle management.
- Incomplete and uncertain observations.
- Multi-factor adherence risk assessment.
- Detection of changing adherence behavior.
- Privacy-sensitive caregiver authorization.
- Concurrent database operations.
- Reliable and non-duplicated alert generation.

These challenges extend beyond conventional create, read, update and delete operations.

## 2. Complex Computing Problem Characteristics

The following characteristics provide a technical justification for CareLink as a candidate Complex Computing Problem.

### 2.1 Depth of Computing Knowledge

The backend combines knowledge from multiple computer science domains:

| Domain | Application in CareLink |
|---|---|
| Algorithms and data structures | Hash-based occurrence matching, sorting and sequence analysis |
| Database systems | Relational modeling, constraints, transactions and migrations |
| Information security | Password hashing, JWT authentication and authorization |
| Software engineering | Layered architecture, regression testing and API contracts |
| Artificial intelligence foundations | Explainable rule-based decision support |
| Distributed systems concepts | Concurrent requests, consistency and idempotent operations |
| Data analytics | Temporal aggregation, missing observations and trend comparison |

The implementation requires these concepts to operate together while maintaining consistent application behavior.

### 2.2 Conflicting Requirements

CareLink must balance several competing requirements:

| Requirement | Competing consideration |
|---|---|
| Early identification of adherence risk | Avoid misleading conclusions from insufficient evidence |
| Caregiver access to patient information | Preserve patient privacy and consent |
| Reliable alert generation | Prevent duplicate alerts and unnecessary notifications |
| Historical accuracy | Handle incomplete medication lifecycle information |
| Strong password hashing | Maintain acceptable authentication performance |
| Flexible scheduling | Maintain deterministic occurrence validation |
| Concurrent request handling | Preserve database consistency |

These trade-offs require explicit engineering decisions rather than a single straightforward implementation.

### 2.3 Non-Trivial Problem Formulation

The system cannot determine adherence accurately by counting only stored dose events.

It must reconstruct expected occurrences from medication schedules and compare them with recorded observations.

Similarly, adherence risk cannot be determined solely from the number of missed doses. Recording coverage, consecutive missed-dose patterns and temporal changes must also be considered.

### 2.4 Interdependence of Components

The backend contains several interconnected subsystems.

Medication schedules determine expected occurrences. Adherence events provide observations. Analytics reconstruct and evaluate behavior. Risk assessments inform alert decisions. Caregiver consent determines who may receive and access those alerts.

An inconsistency in one subsystem can affect the correctness or privacy of another.

### 2.5 Consequences of Incorrect Behavior

Incorrect implementation could result in:

- Misleading adherence percentages.
- False risk classifications.
- Failure to identify concerning adherence patterns.
- Duplicate caregiver alerts.
- Unauthorized access to patient information.
- Loss of historical medication information.
- Inconsistent database records.

These are potential consequences motivating the engineering controls. They are not evidence that the prototype has been clinically validated.

## 3. Algorithm 1 — Schedule-Aware Adherence Reconstruction

### 3.1 Objective

Calculate medication adherence by reconstructing all valid expected dose occurrences within a requested observation window.

### 3.2 Inputs

- Medication schedules.
- Recorded adherence events.
- Observation start date.
- Observation end date.
- Timezone-aware assessment cutoff.
- Schedule start and end dates.
- Scheduled weekdays.
- Schedule deactivation timestamps.

### 3.3 Data Structures

The implementation uses:

- A set of valid schedule identifiers.
- A dictionary indexed by schedule identifier and UTC occurrence timestamp.
- A set of matched event identifiers.
- Counters for expected, taken, missed, skipped and unrecorded doses.

The composite occurrence key prevents confusion between different medications scheduled at the same time.

### 3.4 Algorithm Pseudocode

```text
FUNCTION CalculateAdherence(schedules, events, window, cutoff):

    Validate observation window and cutoff
    Validate unique schedule identifiers

    Create event lookup dictionary

    FOR each recorded event:
        Validate schedule identifier and timestamp
        Normalize timestamp to UTC
        Reject duplicate occurrence keys
        Store event status in lookup dictionary

    Initialize adherence counters
    Initialize matched event set

    FOR each medication schedule:

        Validate schedule configuration

        Determine intersection of schedule dates
        and requested observation window

        FOR each calendar date in the intersection:

            IF weekday is permitted:

                Construct expected UTC occurrence

                IF occurrence is not in the future
                   AND occurrence precedes deactivation:

                    Increment expected count

                    Find matching recorded event

                    IF status is taken:
                        Increment taken count

                    ELSE IF status is missed:
                        Increment missed count

                    ELSE IF status is skipped:
                        Increment skipped count

                    ELSE:
                        Increment unrecorded count

    Reject unmatched recorded events

    IF expected count is zero:
        Return unavailable adherence rate

    ELSE:
        Calculate taken / expected * 100

    Return counts and adherence rate
```

### 3.5 Mathematical Formulation

Let:

- E = number of expected occurrences.
- T = number of taken occurrences.
- M = number of missed occurrences.
- K = number of skipped occurrences.
- U = number of unrecorded occurrences.

The occurrence classification satisfies:

E = T + M + K + U

The adherence percentage is:

Adherence = (T / E) × 100, when E > 0.

When E = 0, the adherence percentage is unavailable rather than zero.

### 3.6 Computational Complexity

Let:

- S = number of schedules.
- D = maximum number of calendar dates examined per schedule.
- N = number of recorded events supplied to the algorithm.

Constructing the event dictionary requires expected O(N) time.

Examining schedule dates requires O(S × D) time.

Dictionary lookups require expected O(1) time per occurrence.

Overall expected time complexity:

O(N + S × D)

Auxiliary space complexity:

O(N + S)

The observation window is limited to 90 calendar days, bounding D.

These complexity estimates describe the in-memory algorithm and exclude database query execution and network overhead.

### 3.7 Design Justification

Hash-based event matching avoids repeatedly scanning every recorded event for each expected occurrence.

The algorithm preserves the distinction between confirmed missed doses and unrecorded doses, preventing missing observations from being automatically interpreted as confirmed non-adherence.

Implementation reference:

`app/analytics/adherence_engine.py`

## 4. Algorithm 2 — Explainable Adherence Risk Scoring

### 4.1 Objective

Evaluate medication adherence risk using multiple interpretable behavioral indicators.

The implemented algorithm is a deterministic rule-based prototype, not a trained machine learning model.

### 4.2 Risk Features

The algorithm evaluates:

- Confirmed missed-dose proportion.
- Longest consecutive missed-dose streak.
- Recording coverage.
- Availability of sufficient observations.

### 4.3 Recording Coverage

Let R represent recorded doses:

R = T + M + K

Recording coverage is:

C = R / E

A definitive risk score is not produced when:

- No expected doses exist.
- Fewer than three expected doses exist.
- Recording coverage is below 50 percent.

These thresholds are prototype engineering choices and have not been clinically calibrated.

### 4.4 Missed-Dose Contribution

The missed-dose proportion is calculated using confirmed missed doses divided by expected doses.

| Missed-dose proportion | Risk points |
|---|---:|
| At least 50 percent | 50 |
| At least 25 percent but below 50 percent | 25 |
| Below 25 percent | 0 |

The thresholds are mutually exclusive.

### 4.5 Consecutive Missed-Dose Contribution

| Longest missed streak | Risk points |
|---|---:|
| Three or more | 30 |
| Exactly two | 15 |
| Fewer than two | 0 |

Streaks are tracked separately for each medication schedule.

Taken, skipped and unknown occurrences interrupt the confirmed missed-dose streak.

### 4.6 Recording Coverage Contribution

For assessments that satisfy the minimum evidence requirements:

| Recording coverage | Risk points |
|---|---:|
| At least 50 percent but below 80 percent | 10 |
| At least 80 percent | 0 |

### 4.7 Base Risk Score

The base score combines the three contributions:

Base score = min(100, missed-dose points + streak points + coverage points)

### 4.8 Risk Classification

| Score | Classification |
|---|---|
| 0–24 | Low |
| 25–59 | Medium |
| 60–100 | High |
| Unavailable | Insufficient data |

### 4.9 Confidence Classification

| Evidence condition | Confidence |
|---|---|
| No expected doses | None |
| Insufficient expected doses or recording coverage | Low |
| Sufficient evidence with coverage below 80 percent | Moderate |
| Coverage of at least 80 percent with sufficient expected doses | High |

Confidence represents the completeness of available recording evidence. It is not a statistical confidence interval or calibrated probability.

### 4.10 Computational Complexity

Let N represent the number of dose occurrences and S represent the number of distinct schedule identifiers.

Timestamp validation requires O(N) time.

Chronological sorting requires O(N log N) time.

Counting statuses and calculating missed-dose streaks require O(N) time.

Overall time complexity:

O(N log N)

Auxiliary space complexity:

O(N + S)

The sorted occurrence list requires O(N) space, while schedule-specific streak tracking requires O(S) space.

### 4.11 Explainability

The algorithm returns human-readable reasons alongside its risk score.

This allows developers and users to understand which adherence indicators contributed to the classification.

The score is not a probability of disease progression, hospitalization or another clinical outcome.

Implementation reference:

`app/analytics/risk_engine.py`

## 5. Algorithm 3 — Temporal Adherence Trend Analysis

### 5.1 Objective

Identify whether recorded medication adherence is improving, stable or declining.

### 5.2 Observation Windows

The algorithm compares two consecutive seven-day periods within a rolling 14-day window.

Given assessment cutoff A:

- Previous period: from A minus 14 days, inclusive, to A minus 7 days, exclusive.
- Recent period: from A minus 7 days, inclusive, to A, inclusive.

All timestamps are normalized to UTC.

### 5.3 Recorded Adherence Rate

For each period:

Recorded adherence rate = taken doses / recorded doses × 100

This differs from the general adherence summary, which divides taken doses by expected doses.

Both periods must contain:

- At least three recorded doses.
- At least 50 percent recording coverage.

Otherwise, the trend is classified as insufficient data.

### 5.4 Trend Calculation

Let P represent the previous recorded adherence percentage and Q represent the recent recorded adherence percentage.

Trend change = Q − P

| Change | Classification |
|---|---|
| At least +10 percentage points | Improving |
| At most −10 percentage points | Declining |
| Between −10 and +10 percentage points | Stable |
| Insufficient observations | Insufficient data |

### 5.5 Computational Complexity

Let N represent the number of supplied dose occurrences.

Partitioning occurrences into the two observation periods requires O(N) time.

Calculating period summaries requires O(N) time.

Overall expected time complexity:

O(N)

Auxiliary space complexity:

O(N)

The current implementation retains period-specific lists and a timestamp set.

### 5.6 Design Justification

A patient may have acceptable historical adherence while experiencing a recent decline.

Comparing two observation periods introduces temporal context that a single aggregate percentage cannot provide.

Implementation reference:

`app/analytics/trend_engine.py`

## 6. Algorithm 4 — Combined Risk Assessment

### 6.1 Objective

Combine the base risk assessment with recent adherence trends.

### 6.2 Algorithm Pseudocode

```text
FUNCTION AssessAdherenceRisk(doses, cutoff):

    Normalize cutoff to UTC

    Select occurrences within the rolling 14-day window

    baseRisk = CalculateRisk(selectedOccurrences)

    trend = CalculateAdherenceTrend(
        selectedOccurrences,
        cutoff
    )

    IF baseRisk.score is unavailable:

        Return insufficient-data risk assessment

    adjustment = 0

    IF trend is declining:

        adjustment = 15

    finalScore = minimum(
        baseRisk.score + adjustment,
        100
    )

    Classify finalScore

    Return score, classification, confidence,
           trend, metrics and explanation
```

### 6.3 Final Risk Formula

Final score = min(100, base score + trend adjustment)

The trend adjustment is 15 points for a declining trend and zero otherwise.

An improving trend is reported but does not subtract risk points.

When the base risk score is unavailable, trend information does not create a definitive risk score.

### 6.4 Computational Complexity

Let N represent all supplied occurrences and W represent occurrences retained within the 14-day window.

Filtering requires O(N) time.

Base risk calculation requires O(W log W) time.

Trend calculation requires O(W) time.

Overall time complexity:

O(N + W log W)

Auxiliary space complexity:

O(W)

These estimates describe the in-memory assessment and exclude database access.

Implementation reference:

`app/analytics/risk_assessment.py`

## 7. Worked Synthetic Risk Example

Consider an assessment containing 14 expected dose occurrences:

| Indicator | Value |
|---|---:|
| Expected doses | 14 |
| Taken doses | 7 |
| Missed doses | 6 |
| Skipped doses | 0 |
| Unrecorded doses | 1 |
| Recorded doses | 13 |
| Longest confirmed missed streak | 3 |

Assume the streak occurs within one medication schedule.

Recording coverage:

13 / 14 × 100 = 92.86 percent

General adherence:

7 / 14 × 100 = 50 percent

Confirmed missed-dose proportion:

6 / 14 × 100 = 42.86 percent

Base risk contributions:

| Component | Points |
|---|---:|
| Missed-dose proportion | 25 |
| Consecutive missed-dose streak | 30 |
| Incomplete recording coverage | 0 |
| Base score | 55 |

The base classification is medium risk.

Assume the previous seven-day period contains five taken and two missed doses.

Previous recorded adherence:

5 / 7 × 100 = 71.43 percent

Assume the recent seven-day period contains two taken, four missed and one unrecorded dose.

Recent recorded adherence:

2 / 6 × 100 = 33.33 percent

Trend change:

33.33 − 71.43 = −38.10 percentage points

The trend is declining.

Final score:

55 + 15 = 70

Final classification: high risk.

Confidence: high.

This example illustrates how the combination of missed-dose patterns and declining adherence can produce a different classification from the base score alone.

All values are synthetic and are not clinical recommendations.

## 8. Caregiver Consent State Machine

### 8.1 Objective

Prevent caregiver access to patient information unless explicit consent and account authorization requirements are satisfied.

### 8.2 Supported States

| State | Active relationship | Access |
|---|---|---|
| Pending | No | Denied |
| Accepted | Yes | Conditionally permitted |
| Declined | No | Denied |
| Revoked | No | Denied |

### 8.3 Supported Transitions

```text
No relationship → Pending

Pending → Accepted
Pending → Declined
Pending → Revoked

Accepted → Revoked

Declined → Pending
Revoked → Pending
```

Reinvitation of eligible declined or revoked relationships creates a new invitation identifier.

This prevents an old invitation identifier from being reused as if it represented the new consent request.

### 8.4 Authorization Predicate

Caregiver access requires all of the following:

- The patient account exists and is active.
- The patient account has the patient role.
- The caregiver account exists and is active.
- The caregiver account has the caregiver role.
- The relationship matches the specified accounts.
- The relationship is active.
- The consent status is accepted.
- The consent response timestamp is present.

Failure of any required condition denies access.

### 8.5 Database-Level Integrity

The database enforces:

- Unique patient-caregiver relationships.
- Non-null consent status.
- Consistency between consent status and relationship activity.
- Required response timestamps for accepted and declined relationships.
- Absent response timestamps for pending relationships.

Application-level checks provide additional protection against malformed legacy data.

### 8.6 Transactional Consent Operations

Consent workflows use database transactions and row-level locking for existing relationship records where implemented.

Relevant state changes and audit records are committed together.

These mechanisms reduce inconsistent state transitions. They do not establish fully linearizable authorization across every concurrent request.

Implementation references:

- `app/services/caregiver_consent_service.py`
- `app/services/caregiver_service.py`
- `app/models/entities.py`

## 9. Caregiver Alert Decision and Deduplication

### 9.1 Objective

Generate relevant caregiver alerts without repeatedly creating equivalent alerts for the same assessment.

### 9.2 Alert Eligibility

The standalone alert engine considers:

- Risk classification.
- Recording confidence.
- Valid caregiver authorization.

Medium-risk and high-risk assessments with sufficient confidence may qualify for alerts.

Insufficient-data and low-risk assessments do not qualify.

### 9.3 Assessment Fingerprinting

Relevant assessment information is serialized into a deterministic representation and hashed using SHA-256.

The fingerprint represents equivalent assessment content for deduplication.

It is not used as a password hash or as proof of clinical correctness.

### 9.4 Database Uniqueness

A database uniqueness constraint combines:

- Patient identifier.
- Caregiver identifier.
- Assessment fingerprint.

Equivalent assessments for the same patient-caregiver pair cannot create multiple alert records with the same fingerprint.

### 9.5 Concurrent Alert Generation

The PostgreSQL implementation uses an atomic conflict-aware insertion mechanism.

If another transaction has already inserted an equivalent alert, the existing record can be identified rather than creating a duplicate.

This is stronger than relying only on a preliminary application-level existence check.

Selected concurrent insertion scenarios are covered by PostgreSQL integration tests.

### 9.6 Complexity Considerations

Let C represent the number of eligible caregivers and B represent the size of the serialized assessment content.

Fingerprint computation requires O(B) time per computation.

Processing eligible caregivers requires a loop over C relationships.

Database operation costs depend on indexes, transaction contention and PostgreSQL execution plans.

The complete alert workflow cannot be accurately characterized using only an in-memory Big-O expression.

### 9.7 Design Boundaries

Alert generation is explicitly triggered through an API operation.

The standalone implementation does not automatically schedule risk evaluations or deliver external push notifications.

Deduplication prevents equivalent fingerprint records, not every possible repeated notification caused by changing assessment content.

Implementation references:

- `app/analytics/alert_engine.py`
- `app/services/alert_service.py`
- `app/services/alert_generation_service.py`

## 10. Security and Database Engineering

### 10.1 Authentication

The backend uses Argon2 password hashing through pwdlib and HS256-signed JWT access tokens.

Authentication controls include token claim validation, expiration checking, active-account verification and rejection of malformed credentials.

Dummy password verification reduces certain timing differences during unsuccessful login attempts.

It does not guarantee identical response times.

### 10.2 Authorization

Protected operations derive user identity from authenticated credentials.

Medication and schedule ownership is verified by the backend rather than trusting identifiers supplied by clients.

Caregiver operations additionally enforce explicit consent and account-role requirements.

### 10.3 Relational Integrity

The PostgreSQL schema uses foreign keys, uniqueness constraints and check constraints to preserve valid relationships and prevent duplicate records.

Specific database constraint failures are distinguished from unrelated integrity failures.

This prevents unexpected database errors from being incorrectly reported as ordinary duplicate-record conflicts.

### 10.4 Migration Engineering

Six version-controlled Alembic migrations establish and evolve the database schema.

Legacy caregiver relationships are migrated to explicit consent states without silently granting access.

Database constraints are subsequently introduced to enforce consent consistency.

## 11. Architecture and Separation of Concerns

CareLink follows a layered backend architecture.

```text
Mobile and Web Clients
          |
          v
FastAPI Routes and Authorization
          |
          v
Business Logic Services
          |
          +----> Analytics Algorithms
          |
          v
SQLAlchemy Data Models
          |
          v
PostgreSQL Database
```

Responsibilities are separated as follows:

| Layer | Responsibility |
|---|---|
| API | HTTP communication and request handling |
| Schemas | Request validation and response contracts |
| Services | Business rules and transactional workflows |
| Analytics | Temporal reconstruction and risk algorithms |
| Models | Relational entities and database constraints |
| Core | Authentication, security and configuration |

This separation supports independent algorithm testing, maintainability and integration with additional clients.

## 12. Verification Evidence

The standalone implementation acceptance baseline contains:

| Engineering metric | Verified baseline |
|---|---:|
| Passing automated test cases | 717 |
| PostgreSQL integration test cases | 44 |
| API operations | 29 |
| Protected API operations | 23 |
| Public API operations | 6 |
| Application database tables | 7 |
| Database migrations | 6 |

Testing covers:

- Authentication and role restrictions.
- Medication ownership.
- Schedule validation.
- Duplicate adherence occurrences.
- Temporal observation boundaries.
- Missing-data handling.
- Risk thresholds and trend calculations.
- Caregiver consent transitions.
- Malformed relationship states.
- Alert generation and acknowledgment.
- Database integrity and transaction rollback.
- Selected concurrent database operations.

The test counts demonstrate verification effort and coverage of implemented behaviors. They do not independently prove clinical validity, complete security or production scalability.

## 13. Algorithm Complexity Summary

| Algorithm | Time complexity | Auxiliary space |
|---|---|---|
| Schedule-aware adherence reconstruction | Expected O(N + S × D) | O(N + S) |
| Base risk scoring | O(N log N) | O(N + S) |
| Temporal trend analysis | Expected O(N) | O(N) |
| Combined risk assessment | O(N + W log W) | O(W) |
| SHA-256 fingerprint computation | O(B) | Dependent on serialization and hashing implementation |

Notation:

- N: number of supplied events or occurrences.
- S: number of schedules or distinct schedule identifiers.
- D: maximum calendar dates examined per schedule.
- W: occurrences retained within the rolling risk window.
- B: serialized assessment size.

These are algorithmic estimates based on the current implementation. They are not measured production performance benchmarks.

Database queries, network communication, transaction contention and framework overhead are excluded.

## 14. Alternatives and Engineering Trade-Offs

| Problem | Simpler alternative | Selected approach |
|---|---|---|
| Adherence calculation | Count stored events only | Reconstruct expected occurrences |
| Missing observations | Treat all missing records as missed | Preserve unknown status |
| Risk assessment | Use one missed-dose threshold | Combine multiple interpretable indicators |
| Temporal analysis | Use lifetime adherence percentage | Compare rolling observation periods |
| Caregiver access | Direct account linking | Explicit consent state machine |
| Duplicate alerts | Application-only existence check | Fingerprint and database uniqueness |
| Database testing | SQLite-only verification | SQLite and PostgreSQL integration tests |

The selected approaches improve specific aspects of correctness, explainability or consistency while introducing additional implementation complexity.

## 15. Limitations and Future Integration

The current standalone backend has the following limitations:

- Risk thresholds are manually defined and not clinically calibrated.
- A trained machine learning model is not integrated into this backend baseline.
- Confidence represents recording coverage rather than statistical uncertainty.
- Patient-specific timezone handling requires further design.
- External notification delivery is not implemented.
- Automatic background risk evaluation is not implemented.
- Production-scale performance benchmarks are outstanding.
- Independent security and privacy reviews remain outstanding.
- Real-world clinical validation has not been conducted.

The planned machine learning integration must be evaluated separately using appropriate datasets, validation methodology and clearly defined prediction targets.

Any future model should be compared against the existing explainable rule-based baseline.

## 16. Conclusion

CareLink's standalone backend addresses interconnected temporal, analytical, security and database consistency problems.

Its computational contribution includes schedule-aware occurrence reconstruction, multi-factor adherence risk assessment, rolling trend analysis and explainable decision support.

Its engineering contribution includes explicit caregiver consent, relational integrity, transactional workflows, concurrent alert deduplication and extensive automated verification.

Together, these characteristics provide a defensible technical argument for considering CareLink a Complex Computing Problem rather than a conventional CRUD application.

Formal classification must be assessed against the university's applicable CCP rubric and approved project requirements.

The implemented system remains an academic decision-support prototype and is not a clinically validated medical prediction system.
