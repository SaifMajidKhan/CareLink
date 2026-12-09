# CareLink — Backend Environment and Setup Guide

- **Project:** CareLink – Medication Adherence & Care Coordination
- **API version:** 0.2.0
- **Branch:** saif-backend
- **Framework:** FastAPI
- **Database:** PostgreSQL
- **Implementation baseline:** c9ded98
- **Intended audience:** Developers, project team members and academic evaluators

## 1. Purpose

This guide describes how to configure, run, verify and maintain the standalone CareLink backend in a local development environment.

The documented commands primarily target Windows PowerShell, which is the environment used during backend development.

This guide does not describe a production deployment.

## 2. Prerequisites

Install the following software before configuring the backend:

| Software | Recommended version | Purpose |
|---|---|---|
| Python | 3.11 | Backend runtime |
| PostgreSQL | 17 | Relational database |
| Git | Recent stable version | Version control |
| VS Code | Recent stable version | Source code editing |
| pgAdmin 4 | Optional | PostgreSQL administration |
| PowerShell | Windows PowerShell or PowerShell 7 | Command execution |

The backend does not require Node.js, Angular, Flutter or Docker for standalone operation.

The Python package versions required by the backend are recorded in requirements.txt.

## 3. Repository Setup

Clone the repository:

```powershell
git clone https://github.com/SaifMajidKhan/CareLink.git
cd CareLink
git switch saif-backend
cd apps/backend
```

If the repository already exists locally, fetch the remote branches and switch to the required branch only after saving any existing work.

```powershell
git fetch origin
git status
git switch saif-backend
```

Do not merge development branches without coordinating with the project team.

## 4. Backend Directory Structure

```text
apps/backend/
├── app/
│   ├── analytics/
│   ├── api/
│   ├── core/
│   ├── models/
│   ├── schemas/
│   ├── services/
│   ├── database.py
│   └── main.py
├── docs/
├── migrations/
│   └── versions/
├── tests/
├── .env.example
├── .gitignore
├── alembic.ini
├── pytest.ini
└── requirements.txt
```

Directory responsibilities:

| Directory | Responsibility |
|---|---|
| app/api | HTTP routes and request authorization |
| app/core | Authentication, security and configuration utilities |
| app/models | SQLAlchemy database entities and enumerations |
| app/schemas | Pydantic request and response schemas |
| app/services | Business logic and database workflows |
| app/analytics | Adherence, risk, trend and alert decision algorithms |
| migrations | Database schema and data migrations |
| tests | Automated regression and integration tests |
| docs | API contracts and engineering documentation |

The local .env file and .venv directory are created separately and must not be committed.

## 5. Python Virtual Environment

Verify the Python installation:

```powershell
py -3.11 --version
```

Create a dedicated virtual environment:

```powershell
py -3.11 -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution, a temporary process-scoped execution policy may be used where permitted:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

Verify the active interpreter:

```powershell
python --version
python -c "import sys; print(sys.executable)"
```

The executable should point to the backend virtual environment.

Install the required packages:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Verify dependency consistency:

```powershell
python -m pip check
```

Expected result:

```text
No broken requirements found.
```

Do not upgrade individual application dependencies without reviewing compatibility and rerunning regression tests.

## 6. PostgreSQL Configuration

### 6.1 Start PostgreSQL

Ensure that PostgreSQL is installed and running.

For the Windows PostgreSQL 17 installation used during development:

```powershell
Get-Service postgresql-x64-17
```

If the service is stopped, start it from an appropriately privileged PowerShell session:

```powershell
Start-Service postgresql-x64-17
```

The exact service name may differ between installations.

Verify the PostgreSQL client:

```powershell
psql --version
```

If psql is unavailable, add the PostgreSQL bin directory to PATH or use the pgAdmin Query Tool.

A typical installation path is:

```text
C:\Program Files\PostgreSQL\17\bin
```

### 6.2 Create a local database role

Connect using the PostgreSQL administrator account:

```powershell
psql -U postgres -h localhost -d postgres
```

Create a dedicated application role:

```sql
CREATE ROLE carelink_user
WITH LOGIN
NOSUPERUSER
NOCREATEDB
NOCREATEROLE
NOREPLICATION
NOBYPASSRLS;
```

Set a strong, unique local password using the psql password command:

```text
\password carelink_user
```

Enter the chosen password when prompted.

Do not reuse credentials from repository history.

If the role already exists, inspect its configuration instead of creating it again.

### 6.3 Create the development database

While connected as the PostgreSQL administrator:

```sql
CREATE DATABASE carelink_db;
GRANT CONNECT ON DATABASE carelink_db TO carelink_user;
```

Connect to the development database:

```text
\c carelink_db
```

Grant the local application role access to the public schema:

```sql
GRANT USAGE, CREATE ON SCHEMA public TO carelink_user;
```

### 6.4 Create the integration test database

Return to the postgres database:

```text
\c postgres
```

Create a separate test database:

```sql
CREATE DATABASE carelink_test_db;
GRANT CONNECT ON DATABASE carelink_test_db TO carelink_user;
```

Connect to the test database:

```text
\c carelink_test_db
```

Grant schema access:

```sql
GRANT USAGE, CREATE ON SCHEMA public TO carelink_user;
```

Exit psql:

```text
\q
```

The test database must remain separate from the development database.

Never configure automated integration tests against a production database or a database containing real patient information.

The local application role is permitted to create schema objects because it also performs migrations in this development setup. Production environments should use separate migration and runtime roles.

## 7. Environment Configuration

Create a local environment file from the template:

```powershell
Copy-Item .env.example .env
```

Only execute this command for a fresh setup. Do not overwrite an existing configured environment file.

Open .env and configure:

```dotenv
DB_HOST=localhost
DB_PORT=5432
DB_NAME=carelink_db
DB_USER=carelink_user
DB_PASSWORD=your_actual_local_database_password

JWT_SECRET_KEY=your_generated_secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

CORS_ALLOWED_ORIGINS=http://localhost:4200,http://127.0.0.1:4200
```

Replace all placeholder values before starting the backend.

### 7.1 Environment variable reference

| Variable | Purpose | Configuration |
|---|---|---|
| DB_HOST | PostgreSQL server hostname | Required |
| DB_PORT | PostgreSQL server port | Required integer |
| DB_NAME | Development database name | Required |
| DB_USER | Database login role | Required |
| DB_PASSWORD | Database login password | Required |
| JWT_SECRET_KEY | Access-token signing secret | Required, minimum 32 UTF-8 bytes |
| JWT_ALGORITHM | JWT signing algorithm | HS256 only |
| ACCESS_TOKEN_EXPIRE_MINUTES | Access-token lifetime | Positive integer, default 30 |
| CORS_ALLOWED_ORIGINS | Approved browser origins | Comma-separated list |
| CARELINK_TEST_MIGRATIONS | Selects test database for migrations | Temporary value 1 when required |

Database connection settings are loaded through python-dotenv and SQLAlchemy.

The application constructs its PostgreSQL connection URL using SQLAlchemy URL.create, which handles special characters in database credentials without manually concatenating a connection string.

### 7.2 Generate a JWT secret

Generate a cryptographically random signing secret:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

This produces a 64-character hexadecimal secret representing 32 random bytes.

Copy the generated value into JWT_SECRET_KEY in the local .env file.

Never include the generated secret in screenshots, reports, source code, shared messages or Git commits.

Changing the signing secret invalidates existing access tokens.

### 7.3 Configure browser origins

The standalone backend uses a restrictive CORS allowlist.

Allowed development origins may include:

```dotenv
CORS_ALLOWED_ORIGINS=http://localhost:4200,http://127.0.0.1:4200
```

Origin values must:

- Use HTTP or HTTPS.
- Match the browser origin exactly.
- Exclude trailing slashes.
- Exclude paths, query strings and fragments.
- Exclude embedded credentials.
- Exclude wildcard characters.
- Use canonical hostname and port formatting.

An empty or missing allowlist disables cross-origin permissions.

CORS is not an authentication mechanism.

### 7.4 Verify environment file protection

Run:

```powershell
git check-ignore .env
git ls-files -- .env
```

The first command should identify the ignored environment file.

The second command should produce no output.

Only .env.example should be version-controlled.

## 8. Database Migration Setup

CareLink uses Alembic to maintain version-controlled database schemas.

Always execute migration commands from apps/backend with the virtual environment activated.

### 8.1 Apply development database migrations

Ensure that the test migration flag is not active:

```powershell
Remove-Item Env:CARELINK_TEST_MIGRATIONS -ErrorAction SilentlyContinue
```

Confirm that DB_NAME in the local environment configuration is carelink_db.

Apply migrations:

```powershell
alembic upgrade head
```

Verify the migration state:

```powershell
alembic current
alembic heads
alembic check
```

Expected revision at the standalone baseline:

```text
5d7bfbe468d1 (head)
```

Expected schema consistency result:

```text
No new upgrade operations detected.
```

### 8.2 Apply test database migrations

Use the explicitly supported test migration flag:

```powershell
$env:CARELINK_TEST_MIGRATIONS = "1"

try {
    alembic upgrade head

    if ($LASTEXITCODE -ne 0) {
        throw "Test database migration failed."
    }

    alembic current

    if ($LASTEXITCODE -ne 0) {
        throw "Test database verification failed."
    }
}
finally {
    Remove-Item Env:CARELINK_TEST_MIGRATIONS -ErrorAction SilentlyContinue
}
```

The migration implementation selects carelink_test_db when the flag is enabled.

Online migrations verify the actual connected database name before proceeding.

Both databases must be migrated to the current head before executing the complete regression suite.

### 8.3 Migration history

| Revision | Purpose |
|---|---|
| ccbe5113dc1b | Create core CareLink tables |
| a2bd0469b6c7 | Add medication lifecycle timestamps |
| 7e4cc329d468 | Create caregiver alerts |
| ace9ffdbdf37 | Add caregiver consent fields |
| 5713ce681a3f | Migrate legacy caregiver relationships |
| 5d7bfbe468d1 | Enforce caregiver consent integrity constraints |

The application contains seven domain tables:

- users
- patient_caregivers
- medications
- medication_schedules
- adherence_events
- caregiver_alerts
- audit_logs

Alembic maintains its own alembic_version table.

Do not manually modify the schema to bypass migration failures.

## 9. Verify Backend Configuration

The following read-only script validates configuration without displaying passwords or JWT secrets:

```powershell
@'
from sqlalchemy import create_engine, text

from app.database import DATABASE_URL
from app.core.jwt_handler import (
    get_jwt_secret,
    get_token_expiration_minutes,
)
from app.core.cors import get_allowed_origins

assert DATABASE_URL.database == "carelink_db"

secret = get_jwt_secret()

print("JWT configuration: OK")
print("JWT secret length valid:", len(secret.encode("utf-8")) >= 32)
print("Token lifetime:", get_token_expiration_minutes())
print("Configured CORS origins:", len(get_allowed_origins()))

for database_name in [
    "carelink_db",
    "carelink_test_db",
]:
    engine = create_engine(
        DATABASE_URL.set(database=database_name)
    )

    try:
        with engine.connect() as connection:
            actual = connection.scalar(
                text("SELECT current_database()")
            )

            assert actual == database_name

            revision = connection.scalar(
                text("SELECT version_num FROM alembic_version")
            )

            assert revision == "5d7bfbe468d1"

            print(database_name, "connection: OK")
            print("Migration revision:", revision)

    finally:
        engine.dispose()

print("Backend configuration verification passed.")
'@ | python -
```

Successful execution confirms basic environment configuration, database connectivity and migration revision consistency.

## 10. Start the Backend

Start the local development server:

```powershell
python -m uvicorn app.main:app --reload
```

The default address is:

```text
http://127.0.0.1:8000
```

Available resources:

| Resource | URL |
|---|---|
| API root | http://127.0.0.1:8000/ |
| Application health | http://127.0.0.1:8000/health |
| Database health | http://127.0.0.1:8000/health/db |
| Swagger UI | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |
| OpenAPI | http://127.0.0.1:8000/openapi.json |

In a separate PowerShell terminal, verify the application:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/health/db
```

All three endpoints should return successful responses when the application and database are operational.

Stop the server using Ctrl+C.

## 11. Automated Testing

### 11.1 Test architecture

CareLink uses pytest for automated regression testing.

The test suite includes:

- Request schema validation.
- Authentication and authorization.
- Medication and schedule workflows.
- Adherence occurrence validation.
- Analytics algorithms.
- Caregiver consent.
- Alert generation and acknowledgment.
- Database integrity.
- Transaction rollback.
- Selected concurrent database operations.
- PostgreSQL migration and constraint verification.

Many application tests use isolated SQLite databases.

PostgreSQL-specific tests use the dedicated carelink_test_db database.

SQLite coverage does not replace PostgreSQL integration verification.

### 11.2 Collect tests

```powershell
python -m pytest --collect-only -q
```

Expected standalone baseline:

```text
757 tests collected
```

### 11.3 Run non-PostgreSQL tests

```powershell
python -m pytest -m "not postgresql" -q --tb=short
```

Expected standalone baseline:

```text
713 passed, 44 deselected
```

The backend environment configuration must still be available because application modules are imported during testing.

### 11.4 Run PostgreSQL integration tests

```powershell
python -m pytest -m postgresql -q --tb=short
```

Expected standalone baseline:

```text
44 passed, 713 deselected
```

The PostgreSQL service must be running, and the dedicated test database must be migrated.

### 11.5 Run the complete regression suite

```powershell
python -m pytest -q --tb=short
```

Expected standalone baseline:

```text
757 passed
```

Test execution time depends on hardware, database performance and password hashing workloads.

The documented test counts apply to the standalone implementation baseline. They may increase during team integration.

## 12. Dependency Security Verification

Check installed package compatibility:

```powershell
python -m pip check
```

Compare installed package versions against the requirements file:

```powershell
Compare-Object (Get-Content requirements.txt) (python -m pip freeze)
```

Review any differences before modifying requirements.txt.

An optional vulnerability scanner can be installed in a separate virtual environment outside the repository:

```powershell
py -3.11 -m venv D:\CareLink-Tools\pip-audit

& "D:\CareLink-Tools\pip-audit\Scripts\python.exe" -m pip install pip-audit
```

Run the scanner from apps/backend:

```powershell
& "D:\CareLink-Tools\pip-audit\Scripts\pip-audit.exe" -r requirements.txt
```

Adjust the tools directory for the local machine.

The vulnerability scanner requires access to vulnerability and package information services.

A result reporting no known vulnerabilities does not guarantee that the application or its dependencies are free of security weaknesses.

## 13. Database Backup

Before applying migrations to a database containing important development data, create a backup.

Example:

```powershell
New-Item -ItemType Directory -Path D:\CareLink-Backups -Force

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"

$backup = "D:\CareLink-Backups\carelink_db_$stamp.dump"

pg_dump -h localhost -U postgres -W -Fc -d carelink_db -f $backup

if ($LASTEXITCODE -ne 0) {
    throw "Database backup failed."
}

pg_restore --list $backup
```

Adjust the backup location and administrative database account as required.

Keep backup files outside the Git repository.

Listing backup contents verifies archive readability but does not prove successful restoration. Restore procedures should be tested separately using a disposable database.

The legacy caregiver consent data migration is intentionally irreversible through an ordinary Alembic downgrade. Recovery from that migration requires an appropriate pre-migration backup.

## 14. Frontend and Mobile Connectivity

### 14.1 Angular development

For a locally running Angular application:

```text
http://localhost:4200
```

The API base URL can be configured as:

```text
http://127.0.0.1:8000
```

The exact Angular browser origin must be included in CORS_ALLOWED_ORIGINS.

### 14.2 Android emulator

An Android emulator commonly accesses the host machine using:

```text
http://10.0.2.2:8000
```

Depending on the development environment, the backend may need to listen on additional interfaces.

### 14.3 Physical device testing

For controlled local network testing, the backend can be started using:

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The mobile application must use the host machine's reachable local network address.

Use this configuration only on a trusted development network with appropriate firewall restrictions.

Do not expose the development server directly to the public internet.

Use synthetic demonstration data rather than real patient records.

Production deployment requires HTTPS and additional security controls.

## 15. OpenAPI Contract Maintenance

After approved API changes, regenerate the version-controlled OpenAPI specification:

```powershell
@'
import json
from pathlib import Path

from app.main import app

path = Path("docs/openapi.json")

path.write_text(
    json.dumps(
        app.openapi(),
        indent=2,
        ensure_ascii=False,
    ) + "\n",
    encoding="utf-8",
)

print("OpenAPI specification updated.")
'@ | python -
```

Verify synchronization:

```powershell
@'
import json
from pathlib import Path

from app.main import app

saved = json.loads(
    Path("docs/openapi.json").read_text(encoding="utf-8")
)

assert saved == app.openapi()

print("OpenAPI specification synchronized.")
'@ | python -
```

Update the API integration guide whenever request schemas, response structures, endpoint behavior or authorization rules change.

## 16. Troubleshooting

| Problem | Recommended action |
|---|---|
| Python command not found | Verify Python installation and PATH |
| Virtual environment activation blocked | Use an approved process-scoped execution policy |
| ModuleNotFoundError | Activate the correct environment and install requirements |
| psql command not found | Configure PostgreSQL bin directory in PATH |
| Database connection refused | Verify PostgreSQL service, hostname and port |
| Password authentication failed | Verify DB_USER and DB_PASSWORD |
| Missing database configuration | Check required environment variables |
| Permission denied for schema public | Verify local role schema privileges |
| Database does not exist | Create the required database |
| Undefined table | Apply Alembic migrations |
| Migration revision mismatch | Inspect Alembic current, heads and history |
| PostgreSQL tests fail | Verify carelink_test_db connectivity and migration state |
| JWT configuration error | Configure a valid secret and HS256 algorithm |
| HTTP 401 | Verify credentials or access-token validity |
| HTTP 403 | Verify the authenticated account role |
| HTTP 404 for linked patient | Verify accepted caregiver consent |
| HTTP 409 | Inspect duplicate records or conflicting resource state |
| HTTP 422 | Validate request fields and business rules |
| Browser CORS error | Verify the exact frontend origin |
| Port 8000 already in use | Stop the conflicting process or configure another port |
| Mobile connection failure | Verify host address, network and firewall configuration |

Do not resolve authentication or authorization failures by disabling security checks.

Do not share complete environment files or sensitive request payloads when reporting errors.

## 17. Git Development Workflow

The standalone backend is maintained on saif-backend until the team agrees on integration.

Before making changes:

```powershell
git branch --show-current
git status
git fetch origin
```

Before committing:

```powershell
git diff --check
git status --short
```

Stage only the intended files.

```powershell
git add path/to/changed_file
git diff --cached --check
git diff --cached --stat
```

Commit and push approved changes:

```powershell
git commit -m "Describe the completed engineering change"
git push origin saif-backend
```

Never commit:

- Local environment files.
- Database passwords.
- JWT signing secrets.
- Access tokens.
- Virtual environments.
- Patient information.
- Database backups.
- Unnecessary generated caches.

Coordinate branch merges and migration changes with the entire team.

## 18. Fresh Setup Acceptance Checklist

- [ ] Correct repository branch selected.
- [ ] Python virtual environment created and activated.
- [ ] Requirements installed successfully.
- [ ] PostgreSQL service operational.
- [ ] Dedicated application database role configured.
- [ ] Development database created.
- [ ] Separate integration test database created.
- [ ] Local environment file configured.
- [ ] JWT secret generated.
- [ ] Environment file ignored by Git.
- [ ] Development migrations applied.
- [ ] Test database migrations applied.
- [ ] Both databases at the expected migration revision.
- [ ] Backend configuration verification passed.
- [ ] API root and health endpoints operational.
- [ ] Swagger UI accessible.
- [ ] PostgreSQL integration tests passed.
- [ ] Complete regression suite passed.
- [ ] OpenAPI specification synchronized.

## 19. Related Documentation

- API_INTEGRATION_GUIDE.md — Endpoint contracts and client integration workflows.
- SECURITY_ACCEPTANCE.md — Implemented security controls and known limitations.
- openapi.json — Machine-readable API specification.
- requirements.txt — Backend dependency versions.
- .env.example — Environment configuration template.

## 20. Deployment and Maintenance Boundaries

This setup guide establishes a reproducible local development procedure for the standalone CareLink backend.

Production deployment requires additional work, including secure secret management, HTTPS, operational monitoring, restricted database roles, rate limiting, backup restoration testing, privacy assessment and independent security review.

The standalone adherence risk engine is an explainable rule-based prototype and must not be represented as a clinically validated prediction system.

Mobile, web and machine learning integrations must preserve the established authentication, authorization, caregiver consent and database integrity controls.

The setup procedure should be revalidated on an independent development machine during team handoff.
