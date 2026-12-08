# Verification record — 1 November 2026

The connected version was first checked in an isolated copy under `C:\CareLink-FYP\validation\patient_app`. After applying changes, Flutter analysis and all 20 tests, all 7 backend tests, and the Angular build passed in the active repository. The final repository Android rebuild ran but timed out waiting for a SQLite build-hook lock held by an earlier build. A fallback rebuild in the isolated folder could not start because automatic permission review timed out twice.

## Checks performed

| Check | Result |
| --- | --- |
| Flutter static analysis | No issues found |
| Flutter tests | 20 passed: 13 existing regression tests, 3 account/outbox tests and 4 reminder regression tests |
| Android debug APK | Earlier preview built successfully; final reminder-fix APK remains unverified due to a build-hook lock and fallback permission-review timeouts |
| FastAPI workflow tests | 7 passed |
| Angular production compilation | Passed |
| Browser sign-up | Fictional caregiver account created in local preview database |
| Browser consent boundary | Pending connection showed no View records action; approval exposed records |
| Browser patient details | Correct taken/upcoming rows, coverage counts and separate timestamps displayed |
| Browser note save | Fictional note saved and visibly displayed |

The Android build initially failed on Java's temporary loopback socket. A short, per-process `jdk.net.unixdomain.tmpdir` resolved this in the validation environment. No persistent Windows security or network setting was changed. Java/plugin compiler warnings remained non-fatal.

## Backend tests cover

- Pending versus accepted consent, unrelated-user denial, immediate revocation, blocked note writes after revocation.
- Patient-only medication/report writes, report idempotency, conflicting submissions, audited corrections, preserved old relationship notes.
- Duplicate daily-time validation, future-report-time validation, schedule-history protection, session logout, public privileged-role rejection.
- Health-reading validation and no inferred skipped-dose counts.
- Administrator metadata boundaries, patient-approved coordinator assignment and disabled-account access denial.
- Deduplicated explicit-skip review items and relationship-bound acknowledgement.
- Fixed synthetic model example separated from patient prediction.

## Not claimed as verified

- Installation and full interaction testing of the new Android app on the user's emulator or a physical phone.
- Physical notification delivery, exact delivery time, reboot recovery, denied-permission handling and notification-action cold launches.
- Complete phone → offline queue → server → browser demonstration with Android networking disabled.
- PostgreSQL execution, concurrent multi-device stress testing, public hosting, email recovery, clinical suitability or real-world ML accuracy.

The browser preview used generated fictional data in a local, ignored database. No genuine patient records were used. No Git commit, push, merge or public deployment was performed.
