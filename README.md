<p align="center">
  <img src="Docs/readme/banner.png" alt="CareLink: medicines on time, family in the loop" width="100%">
</p>

<p align="center">
  <img alt="Flutter" src="https://img.shields.io/badge/Flutter-3.47-02569B?logo=flutter&logoColor=white">
  <img alt="Dart" src="https://img.shields.io/badge/Dart-3.13-0175C2?logo=dart&logoColor=white">
  <img alt="Android" src="https://img.shields.io/badge/Android-8.0%2B-3DDC84?logo=android&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white">
  <img alt="PostgreSQL on Neon" src="https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white">
  <img alt="Render" src="https://img.shields.io/badge/Hosted%20on-Render-46E3B7?logo=render&logoColor=black">
  <img alt="Gemini" src="https://img.shields.io/badge/Prescription%20reading-Gemini-8E75B2?logo=googlegemini&logoColor=white">
  <img alt="Health Connect" src="https://img.shields.io/badge/Health%20Connect-read%20only-4285F4?logo=google&logoColor=white">
  <img alt="scikit-learn" src="https://img.shields.io/badge/ML-scikit--learn-F7931E?logo=scikitlearn&logoColor=white">
</p>

# CareLink

CareLink is our approved BSCS Final Year Project: a medication-reporting and care-coordination app for people managing hypertension or diabetes.

**Patients** get medicine reminders, record each dose with one tap, scan a prescription to add medicines, and track blood pressure and sugar. **Caregivers** (family, carers, nurses) follow only the patients who approve them, see their doses and readings, and get an alert when an important medicine is missed.

> **Status, 16 December 2026: the Android app is complete for this phase.** It is signed for release (`com.salo.carelink`), runs against the live API on Render with data in Neon PostgreSQL, and is available to testers through Google Play internal testing.

## App screenshots

Fictional demo accounts (Ayesha, a patient, and Bilal, her caregiver). No real patient data.

<table>
  <tr>
    <td align="center"><img src="Docs/readme/screen-today.png" width="230" alt="Today screen"><br><b>Today</b><br>Next dose, one-tap “I took it”</td>
    <td align="center"><img src="Docs/readme/screen-scan.png" width="230" alt="Prescription scanner"><br><b>Scan a prescription</b><br>Medicines read from a photo</td>
    <td align="center"><img src="Docs/readme/screen-health.png" width="230" alt="Health screen"><br><b>Health</b><br>Blood pressure, sugar, steps</td>
  </tr>
  <tr>
    <td align="center"><img src="Docs/readme/screen-history.png" width="230" alt="History screen"><br><b>History</b><br>Taken, skipped or not recorded</td>
    <td align="center"><img src="Docs/readme/screen-reports.png" width="230" alt="Reports screen"><br><b>Reports</b><br>7 and 30 days, PDF for the doctor</td>
    <td align="center"><img src="Docs/readme/screen-caregiver.png" width="230" alt="Caregiver home"><br><b>Caregiver</b><br>Approved patients, search, alerts</td>
  </tr>
</table>

## Technology

| Layer | Technology |
| --- | --- |
| Mobile app | Flutter 3.47 / Dart 3.13, Material 3, Android 8.0+ (`com.salo.carelink`) |
| On the phone | SQLite cache and upload queue (sqflite), encrypted secure storage, local notifications, CameraX scanner, Health Connect (read only), PDF reports |
| Sign-in | Email and password (scrypt hashes), native Google and Facebook sign-in verified on the server, hashed session tokens |
| Backend API | Python, FastAPI, SQLAlchemy, Pydantic, deployed on Render (Oregon) |
| Database | Neon serverless PostgreSQL (US East, Ohio) |
| Prescription reading | Google Gemini vision model, two readings compared, drug-list matching, Urdu and English dose directions |
| Machine learning | scikit-learn logistic regression trained on synthetic adherence data (Google Colab), served as an experimental risk estimate |
| Web portal | Angular (separate team member's workstream) |
| Privacy pages | Privacy policy and account deletion pages on Blogger |

## How it fits together

```
Android app (Flutter) ──HTTPS──▶ CareLink API (FastAPI on Render) ──▶ Neon PostgreSQL
        │                                  │
        │                                  └──▶ Gemini (prescription photos, not stored)
        └── Health Connect data stays on the phone
Web portal (Angular) ──HTTPS──▶ same API, same accounts
```

**Progress updated: 16 December 2026.** Since 13 December: profile photos for patients and caregivers, with a crop screen (zoom slider and − / + buttons) before upload; caregiver search by name, label or Patient ID; the end of the Patient ID shown when two patients share a name; an **Add** button in the caregiver top bar; a new CareLink app icon, notification icon and matching in-app logo; demo review accounts; and a Google Play store listing with an internal testing release. Between 8 and 13 December: a first-launch privacy screen with a separate **Help improve CareLink** setting, 30-day account deletion with restore, a redesigned caregiver side with private patient labels, loading skeletons and heart pull-to-refresh on every page, stronger password rules, a prompt when someone signs in with the other role's account, and release signing under the permanent package name `com.salo.carelink`.

The Flutter Android app includes medication schedules, dose reports, history, health readings, profiles and offline reporting. The same app now has a caregiver mode for scanning a patient’s QR code or entering their ID and requesting access. The patient decides whether to approve the request. Patients can photograph a prescription; the app reads it into editable drafts and adds only the medicines the patient confirms. A Reports screen shows 7- and 30-day dose and reading trends, and Activity & vitals reads steps, heart rate, blood pressure and glucose from the phone's health apps through Health Connect, with the patient's permission. The FastAPI backend is hosted on Render (US, Oregon) and stores records in Neon PostgreSQL (US East, Ohio). A separate model was trained on synthetic data, with its Colab notebook and results saved in this repository.

The app work for this phase is complete. Remaining work is outside the app: linking the web portal and the Analytics API to the live backend, public Play Store release (which needs an organization developer account for medical apps), and useful real-world AI prediction.

## Progress at a glance

| Area | Current status |
| --- | --- |
| Planning | Project approved; scope, medication workflows, consent rules and offline behaviour documented |
| Patient app | Connected Flutter app with schedules, reporting, history, reminders and profiles |
| Caregiver mode | Email account, camera QR scanner, manual ID entry and read-only dose updates after approval; physical camera test pending |
| Design | Shorter Today, History, Profile and forms; large text and touch targets retained for older and middle-aged patients |
| Prescription scanning | Photo → editable drafts in about 7 seconds; two readings compared, unknown names flagged, nothing saved until the patient confirms |
| Reports | 7/30-day taken rate, day-by-day chart, per-medicine results, streak, blood-pressure and glucose trends, copy-for-doctor summary; works offline |
| Phone health data | Health Connect (Samsung Health, Mi Fitness, watches): steps, heart rate, BP, glucose; read-only, stays on the phone; real-phone test pending |
| Backend | FastAPI deployed on Render (Oregon) with Neon PostgreSQL (Ohio) |
| Google login | Native SDK implemented; user confirmed that the device account picker opens; completed login and session restoration still need confirmation |
| Facebook login | Native SDK, Android registration and backend verification configured; real-account walkthrough still pending |
| AI/ML | Synthetic-data generation, training and validation completed for a baseline experiment; the app and caregiver alerts show an **experimental** daily risk estimate from this model, labelled as trained on simulated data |
| Web portal | Separate team member's workstream; its completion is not claimed by this app/backend checkpoint |
| Privacy and deletion | First-launch Agree/Decline screen, **Help improve CareLink** switch (Profile), consent history on the server, 30-day account deletion with restore, anonymous training records only with agreement |
| Analytics backend | `saif-backend` linked as a separate Analytics API through the core API's sign-in; kit and guide prepared, deployment pending |
| Profile photos | Patients and caregivers add a photo (camera or gallery), crop and zoom it, and it is saved as a small JPEG (about 20–40 KB); shown only to connected people |
| Caregiver tools | Search by name, private label or Patient ID; Patient ID ending shown for same names; Add patient always in the top bar |
| Release | Signed app bundle (`com.salo.carelink`, version 1.0.0) live in **Google Play internal testing**; store listing, Data safety, health declarations and content rating completed. Public release needs an organization developer account, which Google requires for medical apps |

## Android app: implemented features

### Accounts and profile

- Guest welcome screen; private actions ask the user to sign in or create an account.
- Email/password registration and sign-in, with clearer field validation and errors.
- Secure session storage and account-scoped phone data.
- Editable patient name and chronic condition.
- Patient ID and QR display on a dedicated care-ID page.
- API address configured by the developer, outside the patient-facing account screen.
- Native Google account selection and Facebook SDK integration. The backend checks provider credentials before creating a CareLink session.

### Privacy choices and account deletion

- After the intro, a **Your privacy** screen explains in four points how information is used, links to the full policy and asks **Agree and continue** or **Decline**. Declining explains why CareLink cannot work without agreement.
- A separate **Help improve CareLink** switch (on unless turned off) lets the person allow anonymous records to train CareLink's predictions. It can be changed any time in **Profile → Help improve CareLink**; using the app never depends on it.
- Each choice is saved on the server with its date and policy version. Changing the policy version shows the screen again.
- **Delete my account** (patients: Profile; caregivers: My profile) switches the account off at once: signed out everywhere, and caregivers lose access. Signing in within **30 days** offers **Restore account**; after 30 days everything is permanently deleted.
- Patients who agreed can keep an anonymous copy of their dose and reading history (no name, email, account ID, medicine names, notes or dates, and only with at least 14 days of history). A tick box on the delete screen removes everything instead.
- The opening animation is shorter (1.6 seconds).

### Caregiver side

- Deep-green summary card, patient list with private labels (relation such as father or son, a note and a colour mark) kept only on the caregiver's phone.
- Patient page with a dose ring, readings and chat-style care notes; **Delete my account** sits on **My profile**.
- Signing in with a caregiver email after choosing **I take medicines** (or the reverse) shows a clear prompt instead of silently opening the other side.

### Medication schedules and reports

- Add a medicine schedule with multiple daily times, effective dates and an explicit timezone.
- Manage schedules and confirm when a schedule should end.
- Today shows one dose to focus on; **All doses** opens the rest of the day when needed and shows how many doses are recorded (for example, **1 of 2 recorded**).
- When every dose for the day is recorded, Today says so and keeps the day's doses visible instead of hiding them.
- An **Add medicine** button stays on Today after the first medicine, so patients do not need to search Profile to add another.
- Saving a dose report shows a short confirmation, such as **“Saved: Amlodipine 5 mg taken”**.
- Record **Taken** or **Skipped**, including actual or approximate taken time where relevant.
- Keep the time medicine was reportedly taken separate from the time the report was entered or received.
- Correct a report with a reason and a server audit record.
- Browse History with a date selector and short dose rows. Open a row for full details and any available correction action.
- An unanswered dose remains **Not confirmed**; it is never automatically counted as Skipped.

### Offline reporting and reminders

- Download schedules/history into a local SQLite cache, with the last update time shown.
- Save dose reports to a durable upload queue before sending them to the backend.
- Show **“Saved on this phone—waiting to upload”** while a report is pending. A caregiver receives the server update after upload.
- Handle retries without silently creating duplicate reports; show conflicts for review.
- Keep cached data and queued reports separate for each account/server.
- Protect pending reports during sign-out and prevent a second edit of the same pending report.
- Schedule local reminders for downloaded doses, a 10-minute snooze and one recording follow-up 30 minutes after the original reminder.
- Cancel relevant reminders after a local report. Snooze changes the notification, not the medication schedule.

Android controls notification delivery; exact timing, reboot behaviour and background delivery still need physical-phone acceptance checks.

### Prescription scanning

- **Scan prescription** on Today opens the camera or gallery. Tips and a privacy note are shown before the photo is sent.
- The backend reads the photo twice with a vision model and returns **drafts**; the photo is not stored and no medicine is saved at this stage.
- Each draft shows what was read from the photo, a badge (**Recognised**, **Check this**, or **Not in drug list – please check**), the reasons for any warning and spelling suggestions.
- Dose times are suggested from the written directions: `1+0+1`, `BD`, `TDS`, `HS`, `OD`, and Urdu directions such as روزانہ, صبح, شام, رات and دن میں دو بار. A `4+4+4` direction also becomes **“4 tablets each time”**.
- The patient edits names, strength, instructions, times and duration, ticks **I checked this against my prescription** for each medicine, then adds only the confirmed ones.
- If one reading is slow, the app uses the other and asks the patient to check names carefully; a scan never waits more than 45 seconds.

### Reports

- **Profile → My reports** shows the last **7 or 30 days**: the share of due doses reported taken, Taken / Skipped / Not confirmed counts and a streak of days with every dose taken.
- A day-by-day stacked bar chart and a per-medicine list with progress bars.
- Blood-pressure and glucose averages, latest values and trend lines. Glucose units are never mixed.
- **Copy report for my doctor** copies a plain-text summary to paste into a message.
- Built from data already on the phone, so it also works offline. An unanswered dose counts as **not confirmed**, never as missed, and the screen states that the figures are not a diagnosis.

### Activity & vitals (Health Connect)

- **Profile → Activity & vitals** explains what will be read, then opens Android's Health Connect permission screen.
- With permission it shows today's steps, a 7-day steps chart and daily average, heart rate (latest, average, range) and blood pressure/glucose saved by Samsung Health, Mi Fitness, Fitbit or a watch, with the source app named.
- Read only: CareLink never writes to the patient's health apps. The data stays on the phone and is not uploaded or shared with caregivers. Watch readings are labelled as possibly different from a cuff.
- If Health Connect is missing or needs an update, the screen says so or offers to install it.
- The plugin is reached through one small interface (`data/health_source.dart`), so the screen is tested with a fake source.
- Before asking, the screen states what is read, that it stays on the phone, and that it is never sold or used for advertising, with a privacy-policy link. When Health Connect opens CareLink to explain its permissions, the app shows the privacy policy directly.

### Privacy policy

- In the app: on the first-launch privacy screen, **Profile → Privacy policy** and on **Activity & vitals**.
- Online (use this URL in Play Console): https://carelink-app.blogspot.com/p/privacy.html
- The API serves the same text at `/privacy` as a backup. The text lives in `backend/app/privacy.py`; the app copy (`lib/connected/models/privacy_policy.dart`) and the Blogger page must be updated together.
- Account deletion page for Play Console: https://carelink-app.blogspot.com/p/delete-account.html (copy-ready text in `Claude outputs/`, not committed).
- Still needed before a Play Store release: Gemini paid tier for real patient photos, the Data safety and Health apps declaration forms, and `PRIVACY_CONTACT_EMAIL` on the server.

### Health readings and caregiver consent

- Record blood-pressure and glucose readings with their units and measurement times.
- View saved readings through the connected app.
- Review caregiver requests and permissions before accepting or declining them.
- View active and past connections; confirm removal of caregiver access without a compulsory 7- or 14-day waiting period.
- Caregivers choose **I’m a caregiver** on the welcome screen and use email/password to sign in or create a caregiver account.
- **Add a patient** lets a caregiver scan the QR from **Profile → Your care ID**, or enter the full patient ID. Scanning fills the ID; **Send request** sends it for approval.
- Caregivers see a pending state until the patient approves. Approved connections can open today’s shared doses and reports as a read-only view.

See the [two-account walkthrough](Docs/implementation/caregiver-mobile-and-accessibility.md) for a phone demo and the camera permission fallback.

### UI and file organization

- Today keeps **Scan** and **Add** at the top right, so they do not move down as medicines are added. The dose card shows time and status on one line and places snooze beside **Record dose**.
- Shorter Today, History and Profile layouts bring common actions closer to the top.
- Profile links directly to care ID, care team, health readings, medicines and settings. QR details, reminders and sign-out each have a clear place.
- Medicine, report, correction and reading forms keep the required fields and review steps with fewer repeated headings.
- Shared theme, reusable widgets, separate views, data services, authentication adapters and models.
- Layout checks at 320 logical pixels wide and 1.8 text scale; statuses use words/icons alongside colour.
- Primary teal `#0F766E`, background `#F8FAFC`, main text `#0F172A` and white cards.

See the [design record](Docs/design/colour-scheme.md), [earlier UI work](Docs/implementation/patient-ui-redesign.md) and [latest patient screen changes](Docs/implementation/caregiver-mobile-and-accessibility.md). Final usability checks with patients, caregivers and screen readers remain open.

## Backend and hosting

- FastAPI APIs for accounts, profiles, schedules, dose reports, corrections, readings and caregiver connections.
- Access checks block unrelated users and caregivers without active patient approval. Revocation removes server access.
- Caregiver/coordinator API support for relationship-bound notes, summaries and review items for explicitly reported skips.
- Administrator API boundaries restrict account/activity views to metadata; coordinator assignments remain pending until patient approval.
- Password hashing, expiring sessions, server-side token hashing, request validation and audit records.
- Google/Facebook credential verification on the server; no automatic linking of accounts based only on a matching email address.
- Earlier browser-login routes remain available for older clients; the current Android app uses native SDKs.
- Prescription reading endpoint (`POST /prescriptions/extract`): two parallel vision-model readings, drug-list matching, rule-based dose times (including Urdu directions) and a 45-second limit. See [the backend README](backend/README.md#prescription-photo-reading).
- Render deployment configuration and Neon integration, using pooled request connections and a direct connection for initial table creation.
- `opentelemetry-api` is pinned to `1.45.3`. Version 1.46.0 breaks request handling in FastAPI 0.162, and Render installs fresh packages on every deploy.
- Privacy choices (`GET`/`POST /me/consents`), 30-day deletion (`POST /me/delete`) and restore (`POST /me/restore`). Accounts past their 30 days are purged at start-up and every few hours. Three new tables: `consents`, `account_closures`, `research_records`.
- `python -m app.research_export training.csv` exports anonymous training rows from people who agreed; export files are ignored by Git.
- Repeatable Neon/API smoke test verified fictional account creation, persisted schedules/reports/readings, duplicate prevention, consent and revocation; temporary test records were cleaned up.

| Hosted resource | Address |
| --- | --- |
| API | [CareLink API](https://carelink-api-us.onrender.com) — Render free web service `carelink-api-us`, Oregon (US West) |
| Health check | [API health](https://carelink-api-us.onrender.com/health) |
| API documentation | [Interactive API reference](https://carelink-api-us.onrender.com/docs) |
| Database | Neon PostgreSQL project `CareLink-DB`, AWS US East 2 (Ohio), free plan |

On 8 December 2026 the API moved from Singapore to Oregon because the prescription-reading service does not accept requests from the Singapore region. The old Singapore service is suspended, and the Neon database password was changed and updated in Render. The free service sleeps after 15 minutes without requests and takes about a minute to wake; open the health check a few minutes before a demonstration, or use an uptime monitor during demo week.

The phone communicates with the API and never receives database credentials. Provider secrets and database URLs stay in private environment configuration. This deployed development service does not yet establish production readiness.

## Android identity and social-login status

- App name: **CareLink**.
- Permanent application ID: **`com.salo.carelink`** (renamed from `com.carelinkteam.patient` before the first Play upload).
- Google Android OAuth clients and the Meta Android platform settings must list `com.salo.carelink` with the debug, upload and Play App Signing certificates.
- The APK package/activity and signing certificate were checked. The debug APK is installed and starts on the emulator.
- The native Google account picker opens in the new app, as confirmed by the user. Choosing an account, returning to Today and staying signed in after reopening are still awaiting confirmation.
- Both deployed native endpoints are enabled and reject invalid credentials with HTTP 401. These checks do not establish successful real-account login.
- Facebook uses its installed app when available and may use a secure browser/custom tab as the SDK fallback. The current emulator has Google Play services but no Facebook/Facebook Lite app.
- The local Android SDK settings file is ignored by Git. Google Client Secret and Facebook App Secret remain on the backend.

The new package is a separate installation from `com.example.carelink_patient`. Server records stay with their accounts; the old installation's local cache and pending reports are not automatically copied. Production signing, Play App Signing certificate registration and the first Play Console bundle upload remain separate work. Play Console has not yet confirmed package availability through a first upload.

See the [native sign-in guide](Docs/implementation/native-social-sign-in.md) for setup and verification details.

## AI/ML: completed experiment and evidence

Public dataset options were researched for daily adherence prediction. No suitable unrestricted real daily hypertension/diabetes dataset was verified in that research, so the prototype pipeline uses clearly labelled synthetic data.

Completed work:

1. Created a reproducible generator with seed 42: **120 fictional patients**, **90 days**, **16,380 dose records**.
2. Prepared **9,120 daily examples**, with historical features and separate patient groups for training, validation and testing.
3. Identified **2,072 unknown outcomes** across all splits; unknown outcomes are excluded from the binary-model evaluation rather than treated as skips.
4. Trained a logistic-regression baseline on **4,842 resolved examples** and evaluated it on **1,081 validation examples**.
5. Ran the training in Google Colab and saved the notebook, validation report and model parameters as evidence.
6. Added a separate backend research-example endpoint, and later an experimental daily risk estimate (`/patients/{id}/risk`) shown in the patient's app and to approved caregivers, always with the note that it comes from simulated data and is not a medical assessment.

| Recorded synthetic validation result | Value |
| --- | --- |
| Logistic-regression accuracy | 71.3% |
| Majority-baseline accuracy | 66.6% |
| Recall for reported-skip days at threshold 0.5 | 29.9%: detected 108 of 361; missed 253 |
| Final held-out test evaluation | Not performed |

These results measure the invented simulator. They do not show that the model predicts real missed medicine or is clinically useful. The target is a reported outcome, not proof of medicine ingestion. Threshold review, independent real-data feasibility and later-calendar-period evaluation remain unfinished. The in-app estimate is therefore labelled **Experimental**.

Anonymous records from people who switch on **Help improve CareLink** can now be exported (`python -m app.research_export`) to retrain the model on real usage later.

- [Synthetic generation, preparation and training instructions](ML/synthetic/README.md)
- [Executed Colab notebook](ML/notebooks/CareLink_Synthetic_Model_Training.ipynb)
- [Validation report](ML/evidence/colab-synthetic-baseline/validation_report.json)
- [Saved synthetic-model parameters](ML/evidence/colab-synthetic-baseline/model_parameters_SYNTHETIC.json)
- [Earlier dataset research and options](Docs/planning/daily-prediction-data-options.md)

The earlier research document records the decision before training; the results above and the committed training evidence describe the later completed experiment.

## Latest recorded verification

The table includes the latest mobile checks and earlier backend and deployment checks.

| Check | Result |
| --- | --- |
| Flutter static analysis | No issues found (8 December 2026) |
| Flutter automated tests | **60 passed** (8 December 2026), after removing 13 tests that only covered the retired local-only prototype and adding 3 Today-screen tests |
| Backend automated tests (latest) | **108 passed** (16 December 2026), adding profile-photo upload, size limits and who can see a photo |
| Backend automated tests | **104 passed** (13 December 2026), including consent history, 30-day deletion and restore, anonymous research copies and the training export |
| Backend automated tests | **69 passed** with `opentelemetry-api` 1.45.3, using isolated test databases (8 December 2026), including 19 prescription-reading tests |
| Reports and Activity tests | **17 passed** (8 December 2026): report calculations, Reports screen, Health Connect screen with a fake source, and small-phone/large-text layouts |
| Android build with Health Connect | App builds and runs on the emulator with compileSdk 37, minimum Android 8 and `FlutterFragmentActivity` (8 December 2026) |
| Hosted prescription scan | Fictional test prescription read in **6.6 seconds** using both readings; Urdu once-daily direction, `2+2+2` times and drug-list badges shown correctly (8 December 2026) |
| Emulator walkthrough | Add medicine, record a dose, history and correction, care ID, care team, blood-pressure reading, medicines list and reminder permission checked with fictional data (7–8 December 2026) |
| Root `npm run build` | Passed: Neon configuration loaded and Python backend compiled |
| Android debug build | Updated APK built and package ID/camera permission checked (9 November 2026); the earlier build was installed and launched on the emulator |
| Patient UI checks | 320-pixel-wide layouts at 1.8× text, plus a short screen with multiple doses and reachable report/correction actions |
| Caregiver mobile checks | Automated QR parsing, manual input, request confirmation, pending/approved/revoked state and read-only display; physical camera test pending |
| API consent recheck | Existing request, approval, dose reporting and revocation test passed against an isolated database (9 November 2026) |
| Earlier HTTP-to-Neon smoke test | Passed persistence, duplicate prevention, consent/revocation and test-data cleanup |
| Deployed native authentication | Both providers enabled; invalid Google/Facebook credentials rejected with 401 |
| User's native Google check | Account picker opens; successful login/session restoration still pending confirmation |

Automated checks cover account gates, validation, offline persistence, report/correction payloads, reminder logic, consent, native credential exchange and rejected credentials. They do not replace complete physical-phone walkthroughs.

The root build command checks backend tooling; it does not build the Flutter APK or the separate web portal.

## Technology and repository structure

| Location | Purpose |
| --- | --- |
| `apps/patient_app/` | Flutter/Dart Android patient and caregiver app and its tests |
| `apps/patient_app/lib/connected/` | Connected screens, views, authentication, API client, SQLite cache/outbox and reminders |
| `apps/patient_app/lib/core/theme/` | Shared colours, typography and control styles |
| `backend/app/` | Python/FastAPI API, security, storage and authentication |
| `backend/tests/` | Backend workflow, configuration and authentication tests |
| `ML/synthetic/` | Data generator, example preparation, baseline training and tests |
| `ML/notebooks/` | Google Colab training notebook |
| `ML/evidence/` | Saved model-training evidence |
| `Docs/` | Requirements, design, deployment and implementation records |
| `web-portal/` | Angular/TypeScript portal: separate member's workstream, not changed on this branch |
| `render.yaml`, `neon.ts` | Hosting/database configuration without secret values |

The earlier local-only Flutter prototype (`lib/features/`, `lib/app.dart`, `lib/core/navigation/`, `lib/core/notifications/`) and its tests were removed on 8 December 2026, because `main.dart` only starts the connected app. They remain available in Git history. Its demo database is never uploaded into a connected account.

## Next steps, in order

1. **Link the Analytics API:** this branch's `backend/` stays the core API that the app and Render use. Saif's backend (`saif-backend`, `apps/backend/`) is linked as a separate Analytics API that reads data through the core API with the same sign-in: apply the linked-analytics kit, create the `carelink_analytics` database in Neon and deploy `carelink-analytics` on Render.
2. **Finish social-login acceptance:** complete Google login and reopening/session checks; test Facebook with a real account and its app-switch/fallback behaviour.
3. **Run the complete patient journey on a physical phone:** sign in, create schedules, report/correct doses, view history, edit profile and save readings against the hosted API.
4. **Verify offline and reminder behaviour on that phone:** save offline, restart, reconnect, confirm upload and caregiver visibility; test denied permissions, background delivery, snooze and reboot recovery.
5. **Test the mobile caregiver flow on two phones:** scan the QR, repeat with manual ID entry, approve or decline, view permitted updates and check that removal blocks access. Ask older and middle-aged users to try the shorter patient screens.
6. **Continue ML work:** review the validation threshold and error trade-offs, retain the held-out test for final evaluation, and seek suitable real data before making personal-prediction claims.
7. **Doctor profile:** decide the doctor role's permissions, then add the hospital/clinic and show it with the doctor's name in care requests.
8. **Health Connect on a real phone:** connect a phone with Samsung Health or Mi Fitness and check steps, heart rate and source names.
9. **Prescription scanning accuracy:** measure accuracy on 20–30 fictional prescriptions (names, strengths and times read correctly), and extend the drug list with Pakistan's DRAP registered-drug list.
10. **Prepare production features and public release:** email ownership checks/password recovery, authenticated provider linking if required, durable abuse controls, versioned schema migrations/backup procedures, encrypted phone databases, and an organization developer account (registered organization and D-U-N-S number) for the public Play Store release.

CareLink currently records reports and supports coordination. It does not diagnose, prescribe or recommend treatment changes.

## Project documents and running the app

- [Approved project scope](Docs/planning/project-scope.md)
- [Medication, consent and offline requirements](Docs/requirements/medication-workflow.md)
- [Patient app run instructions](apps/patient_app/README.md)
- [Backend run instructions](backend/README.md)
- [Neon integration verification](Docs/implementation/neon-verification.md)
- [Render deployment guide](Docs/implementation/deploy-render.md), including the move to the US server
- [Account and social-login setup/history](Docs/implementation/account-and-social-sign-in.md)

Some implementation documents describe earlier checkpoints. Use this dated README and the latest linked verification notes for the current overall status.

## Team and Git workflow

- Active repository: `C:\CareLink-Repo`.
- Continue this work on the existing **`saleem`** branch, keeping changes in focused commits.
- App/backend/AI and portal work follow the team's ownership split; portal changes are saved by its owner.
- Push app and documentation checkpoints to `saleem`. Keep them unmerged into `main` until review. Merging now would conflict, because `main` removed `backend/` (PR #18) and moved `ML/` into `ai/`.
- Only Saleem pushes this branch to GitHub; AI assistants prepare changes locally.
- Keep private environment files, Android local SDK settings, passwords/tokens, real patient information, generated builds, local databases and dependency folders out of Git.
