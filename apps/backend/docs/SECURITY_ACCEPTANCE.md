# CareLink — Backend Security Acceptance

- **Project:** CareLink – Medication Adherence & Care Coordination
- **Component:** Standalone FastAPI Backend
- **Branch:** saif-backend
- **Implementation baseline:** c9ded98
- **Assessment date:** December 9, 2026
- **Status:** Standalone implementation security remediation completed

## 1. Purpose

This document records the security controls implemented and verified in the standalone CareLink backend before integration with the mobile application, web portal and machine learning components.

The assessment establishes an engineering baseline for integration. It does not constitute an independent penetration test, regulatory certification or production security approval.

## 2. Implemented Security Controls

### 2.1 Authentication

- Password hashing using Argon2 through pwdlib.
- JWT authentication using the HS256 algorithm.
- Minimum JWT secret length enforcement.
- Required token claim validation.
- Token expiration and token type validation.
- Rejection of malformed, expired and incorrectly signed tokens.
- Rejection of deleted and inactive accounts.
- Dummy password verification for missing and inactive accounts.
- Maximum login password length enforcement.
- Safe rejection of supported malformed password hash cases.
- Consistent invalid-credential response messages.

### 2.2 Authorization

- Role-based access restrictions.
- Public registration restricted to patient and caregiver accounts.
- Patient-specific medication ownership enforcement.
- Nested medication and schedule ownership verification.
- Adherence record access restrictions.
- Caregiver dashboard authorization.
- Caregiver alert ownership verification.
- Protection against unauthorized account privilege assignment.

### 2.3 Caregiver Consent

Caregiver access requires:

- An active patient account with the patient role.
- An active caregiver account with the caregiver role.
- A relationship between the specified patient and caregiver.
- An active relationship.
- Explicit accepted consent.
- A non-null consent response timestamp.

Pending, declined, revoked and inconsistent relationships are denied access.

Database constraints enforce consent status and relationship consistency. Application-level checks provide additional defense in depth.

### 2.4 Input Validation

- Pydantic request schema validation.
- Rejection of unexpected request fields.
- Registration name normalization.
- Registration password length restrictions.
- Medication date validation.
- Schedule date and weekday validation.
- Rejection of timezone offsets in schedule times.
- Rejection of nonzero fractional-second schedule times.
- Validation of recorded dose occurrences.
- Controlled medication validation error messages.

### 2.5 Database Integrity

- PostgreSQL relational constraints.
- Foreign key enforcement.
- Unique email enforcement.
- Unique scheduled-dose occurrence enforcement.
- Caregiver relationship uniqueness.
- Caregiver alert deduplication.
- Transaction rollback on classified integrity failures.
- Specific database constraint error classification.
- Version-controlled Alembic migrations.
- Dedicated PostgreSQL integration test database.

### 2.6 Auditability

Audit records are maintained for selected security-sensitive workflows, including caregiver consent changes, caregiver dashboard access, risk alert evaluation and alert acknowledgment.

Relevant workflow changes and audit records are committed transactionally where implemented.

### 2.7 Configuration and Repository Security

- Environment-based database credentials.
- Environment-based JWT configuration.
- Environment-based restrictive CORS allowlist.
- Disabled wildcard CORS configuration.
- Disabled application debug mode.
- Git ignore rules for local environment files.
- Dependency consistency and vulnerability checks.
- Separation of development and integration test databases.

## 3. Verified Implementation Baseline

The implementation baseline at commit c9ded98 achieved:

| Verification | Result |
|---|---|
| Automated regression suite | 717 passing cases |
| PostgreSQL integration coverage | 44 cases |
| API operations | 29 |
| Public API operations | 6 |
| Protected API operations | 23 |
| Application database tables | 7 |
| Alembic migrations | 6 |
| Latest migration revision | 5d7bfbe468d1 |
| ORM and migration consistency | No new upgrade operations detected |
| Git working tree after implementation commit | Clean |

Testing includes schema validation, service behavior, API authentication and authorization, caregiver consent, alert generation, database constraints, transactional rollback and selected concurrent database operations.

## 4. Known Limitations and Deployment Requirements

| Area | Limitation or required action |
|---|---|
| Transport security | Configure HTTPS for public deployment. |
| Login abuse | Introduce deployment-level rate limiting and request-size restrictions. |
| Account enumeration | Dummy verification mitigates timing differences but does not guarantee identical response times. Registration reports duplicate emails. |
| Token lifecycle | Individual access-token revocation and refresh-token rotation are not implemented in this baseline. |
| JWT configuration | Secret and algorithm validation occur during token operations; comprehensive startup configuration validation remains a deployment improvement. |
| Consent concurrency | Authorization checks do not guarantee linearizable revocation during concurrent requests. |
| Consent timestamps | Timestamp presence is enforced; authenticity and complete chronological validation are not independently established. |
| Historical alerts | Existing alerts are retained when access is revoked. Reacceptance may restore access to retained alerts. |
| Audit security | Audit records are not independently tamper-proof, and denied access attempts are not comprehensively audited. |
| Database privileges | Separate production migration and runtime database roles should be established. |
| Scalability | Pagination, workload limits and production-scale performance testing remain integration considerations. |
| CORS | CORS restricts browser access and is not a substitute for authentication. Unexpected server errors may omit CORS headers. |
| Validation | Some application-level validation rules are not duplicated as database constraints. |
| Error handling | Unexpected failures require sanitized operational logging and monitoring. Request validation responses are now sanitized. Operational logging and other error paths still require independent review before public deployment. |
| Repository history | Historical credential-like values require review and rotation wherever reused. Filename checks do not establish that all repository content is secret-free. |
| Risk assessment | The standalone risk engine is rule-based decision support, not a clinically validated prediction system. |
| Alert delivery | Alert generation is explicitly triggered through the backend workflow; external push delivery and background scheduling require integration. |
| External verification | Independent penetration testing, privacy assessment and production security review remain outstanding. |

## 5. Integration Security Requirements

During integration:

1. Preserve patient ownership and caregiver consent restrictions.
2. Reconcile identity models before combining authentication implementations.
3. Review all newly introduced public and protected API operations.
4. Validate social authentication and external identity providers.
5. Preserve transactional integrity and database migration history.
6. Avoid storing credentials, tokens or sensitive patient information in source control.
7. Repeat regression testing after each integration milestone.
8. Review mobile and web token storage mechanisms.
9. Reassess deployment configuration and dependency vulnerabilities.
10. Document any changes to the established security baseline.

## 6. Acceptance Conclusion

The standalone CareLink backend has completed its planned security implementation and remediation activities.

The verified implementation baseline is suitable for controlled development, academic demonstration and subsequent team integration, subject to the documented limitations.

Production deployment and processing of real patient information require additional security, privacy, operational and clinical review.

Any subsequent changes to the security-sensitive implementation must undergo regression testing and appropriate review.

## Final Standalone Acceptance Update

The subsequent validation-response hardening milestone
resolved the confirmed disclosure of rejected request values.

The centralized request validation handler now returns
controlled error types, recognized field locations and safe
messages without rejected input or raw validation context.

The exported OpenAPI specification documents both sanitized
request validation errors and string-based business-rule errors.

Final regression verification:

- Complete automated suite: 757 passing cases.
- Non-PostgreSQL tests: 713 passing cases.
- PostgreSQL integration tests: 44 passing cases.
- New validation security and OpenAPI tests: 40 passing cases.
- API operations: 29.
- API version: 0.2.0.

The original 717-test implementation baseline is retained
above as historical verification evidence.

Standalone backend acceptance does not establish production
readiness, clinical validity or successful team integration.
