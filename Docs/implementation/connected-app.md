# Connected CareLink implementation

Updated: 1 November 2026. This is an FYP demonstration for fictional data, not clinical deployment.

## Sources and precedence

Reviewed the current Template #4, project-scope.md, medication-workflow.md (WF-01 through WF-07 and AC-01 through AC-41), progress.md, colour-scheme.md, ML feasibility/data decisions, README, and current application code. Later user decisions take precedence over historical proposals. The user's request to build directly supersedes the previous code-pasting workflow. Work remains on `saleem`; nothing is committed or pushed automatically.

## Architecture

- Flutter: the new `lib/connected/` module is the connected patient flow. The original demo screens and their regression tests remain available in source; their database is not migrated or uploaded.
- FastAPI: `backend/app/`, with separate database, validation, security, research and HTTP modules.
- SQLAlchemy: PostgreSQL-compatible persistence; SQLite is the local demonstration default. PostgreSQL acceptance testing remains separate.
- Angular: caregiver, coordinator and administrator portal in `web-portal/`. Existing team ownership attribution is retained; new implementation was assistant-generated at Saleem's request.
- Phone cache: account AND server scoped SQLite; sign-in token in platform secure storage. Health cache is not encrypted, so use fictional data only.
- Synthetic ML lab: fixed invented example using the existing saved logistic model. No patient records enter this endpoint and no care alerts depend on it.

## Decisions for previously open details

These are implementation choices for review, not claims of faculty approval.

1. Daily schedules use an explicit IANA timezone, default Asia/Karachi. Travel does not automatically change schedule timing. Existing schedule fields are immutable; ending future days and creating a new schedule preserves old expectations.
2. An elapsed unanswered dose says Not confirmed immediately; no inference of missed medicine. No universal medically-late threshold is invented. Dates/times remain available for human review.
3. Corrections require a reason and expected server version. The previous report is retained in the audit trail. Conflicting uploads remain on the phone until reviewed; no silent last-write-wins policy.
4. Reporting coverage is (taken reports + skipped reports) / elapsed expected doses. It is not an ingestion or clinical adherence measure. Future doses are excluded. Zero expected doses returns no percentage.
5. Coordinators are provisioned by the operator, assigned by an administrator, then explicitly approved by the patient. They have the same read/note boundaries as caregivers, limited to their active relationships.
6. Administrators see account metadata and audit metadata, not patient health records or correction bodies. Public registration cannot grant privileged roles.
7. A re-created relationship starts with a new note thread. Old notes remain in storage but the new relationship cannot retrieve them. Patients can read notes within their active relationship.
8. Reports retry on app launch, resume, periodic foreground refresh and manual refresh. There is no claim of continuous background network upload. Pending reports block ordinary sign-out; same-account session renewal preserves them.
9. Reminders cover the downloaded seven-day horizon. There is one 30-minute recording prompt and a separate 10-minute user snooze. Android inexact scheduling is used; delivery may be delayed. Refresh renews the horizon. Force-stop, power-off and disabled permissions prevent delivery. Physical-device tests are outstanding.
10. Care-team review items come only from explicit skipped reports; one item per report version and relationship. Acknowledgement does not alter patient reports. No automatic diagnosis or treatment instruction is generated.

## Feature traceability

| Scope | Implementation | Verification / remaining limit |
| --- | --- | --- |
| Patient identity/profile | Registration, login, secure token storage, editable name/condition, QR/ID | API authorization tested; Android interaction review still needed |
| Medication schedules | Patient-only creation, unique daily times, effective dates, fixed timezone, review dialog, stop future days | API validation and role denial tested; prescription entered by user |
| Dose reporting | Taken/skipped, actual and entry times, approximation, retrospective history, corrections | API idempotency/conflict/audit tests and phone outbox tests |
| Offline | Account-scoped cache and durable outbox, acknowledgement, error/conflict review | Restart, scope isolation, duplicate and conflict tests |
| Caregiver consent | Request via ID/QR, patient approval/decline, immediate remove/leave | End-to-end API permission/revocation tests |
| Health readings | BP/glucose with explicit units and timestamps | Validation tests; no diagnosis |
| Care notes | Connection-specific notes; patient reading and caregiver writing | Other-relationship access denied; new relationship does not inherit notes |
| Reminders | Schedule, single follow-up, snooze, report cancellation, boot receiver | Code/build checks; real-device delivery/tap/reboot tests remain |
| Reports | Date-filtered dose table, counts, coverage, readings, notes, print | Summary checks; print is browser-generated |
| Coordinator/admin | Private bootstrap, patient-approved assignment, account status, metadata audit | Privilege escalation, consent and disable-account tests |
| Alerts | Explicit-skip review items with acknowledgement | Dedupe/permission tests; no push to caregivers |
| ML | Separate reproducible synthetic example and prior metrics | Research endpoint tested; real prediction not validated or deployed |

## Known remaining work before claiming the whole approved FYP is complete

- Physical Android notification tests, UI and offline/reconnect end-to-end testing with the running portal.
- Production deployment, PostgreSQL verification/migrations, HTTPS, backup/recovery procedures and operational monitoring.
- Email ownership verification, forgotten-password flow, persistent abuse limiting and encrypted health cache.
- Patient photo upload, richer trends/exports, risk history and evaluated real-data prediction.
- Timezone edge cases including daylight-saving ambiguity/nonexistent local times need explicit acceptance tests; default Karachi avoids these transitions.
- Schedule-edit atomic replacement, background upload outside the running app, broader retrospective range, and multi-device background reminder suppression.

Do not describe synthetic validation accuracy as patient accuracy, or a successful source build as proof of notification delivery. No automatic commit, push, deployment or external message was performed.
