# Run the connected CareLink demonstration

Use fictional names, medicines and readings. Do not use genuine patient information.

## 1. Start the API

Open PowerShell:

```powershell
Set-Location C:\CareLink-Repo\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Keep this terminal open. Open http://localhost:8000/docs to inspect the API. SQLite data stays in `backend/carelink-demo.db` and must not be committed. PostgreSQL can be selected through `DATABASE_URL`; it is not necessary for the first local demonstration.

## 2. Start the portal

In a second PowerShell:

```powershell
Set-Location C:\CareLink-Repo\web-portal
npm.cmd ci
npm.cmd start
```

Open http://localhost:4200 and create a caregiver account. This account is separate from the patient account. Keep the terminal open. Session tokens stay in browser memory; refreshing the page requires sign-in again.

## 3. Run the patient app

Start the existing Android emulator. In Android Studio open `C:\CareLink-Repo\apps\patient_app` and run `lib/main.dart`, or use:

```powershell
Set-Location C:\CareLink-Repo\apps\patient_app
flutter --no-version-check pub get
flutter --no-version-check run -d emulator-5554
```

The emulator API address is `http://10.0.2.2:8000`; the portal address is `http://localhost:8000`. Android debug configuration permits HTTP only for local development hosts. Public deployment needs HTTPS.

If Gradle reports `Unable to establish loopback connection` with `UnixDomainSockets.connect`, the isolated validation environment required a short Java socket directory. This is a per-terminal workaround, not a Windows environment change:

```powershell
New-Item -ItemType Directory -Force C:\CareLink-FYP\java-tmp | Out-Null
$env:JAVA_TOOL_OPTIONS='-Djdk.net.unixdomain.tmpdir=C:\CareLink-FYP\java-tmp'
```

Java's documented socket path limit and property are described in [Oracle's networking guide](https://docs.oracle.com/en/java/javase/24/core/java-networking.html?embed=1). Do not delete Gradle caches or reinstall Flutter to resolve an unrelated network download error.

## 4. Supervisor demonstration

1. Create a fictional patient account on Android; edit its name and chronic condition.
2. Add a daily medication schedule with two different times. Review before saving.
3. Copy its Patient ID from Profile into the caregiver portal's request form. QR scanning is available only when the browser supports BarcodeDetector and grants camera permission; manual ID entry always works.
4. Show that the caregiver cannot open records while the request is pending.
5. Patient opens Profile → My caregivers & requests, reviews the sharing list and accepts.
6. Record a dose; refresh the portal to see the uploaded report. Taken time, entry time and server receipt time remain distinct.
7. Stop the API temporarily, record another due dose, and show the pending-upload message. Restart the API and refresh; the report should upload once.
8. Add a fictional BP or glucose reading online; refresh the caregiver view.
9. Add a caregiver note and view it from the patient connection.
10. Correct a report with a reason. The old report remains in the server audit.
11. Remove the caregiver from the patient app and demonstrate that subsequent API reads and note writes are denied.
12. Run the separate synthetic model example; explain its invented data and limitations.

Notification demonstration: enable reminders from Profile, create a schedule a few minutes ahead, refresh reminders, return to the Android Home screen and observe. Test Taken/Skipped opening a form, snooze, reporting cancellation, reboot recovery and permission denial. Do not claim these checks passed until observed on a physical phone.

## Privileged demonstration roles

Create an administrator or coordinator locally; passwords are entered privately:

```powershell
Set-Location C:\CareLink-Repo\backend
.\.venv\Scripts\python.exe -m app.manage admin --email admin@example.test --name "Demo Admin"
.\.venv\Scripts\python.exe -m app.manage coordinator --email coordinator@example.test --name "Demo Coordinator"
```

Sign in through the portal. The administrator can propose a coordinator assignment using IDs. Patient approval is still required. Administration does not grant health-record access.

## Git checkpoint

Review `git status` on `saleem`. Stage only the connected implementation, relevant app dependency/configuration files and documentation. Keep older research/design changes separate. Never stage `.venv`, databases, `node_modules`, `dist`, APKs, build caches or secrets. Run analysis/tests/build before creating a reviewable commit and PR. Keep `saleem` after merging.
