# CareLink Care Portal (Angular)

Web portal for caregivers, coordinators and admins. Patients use the Android app.
Talks only to the CareLink FastAPI backend (`src/app/core/config.ts`, default `https://carelink-api-orjq.onrender.com`).

## Run

```bash
npm install
npm start          # http://localhost:4200
npm test           # unit tests (Vitest)
npm run build      # production build in dist/portal
```

The live API only accepts browsers from origins listed in its `CORS_ORIGINS` setting on Render.
`http://localhost:4200` must be in that list for local use, plus the portal's own address once it is hosted.

## What each role can do

| Role | Pages | API endpoints used |
|---|---|---|
| Caregiver | Dashboard (all patients, this week's numbers), add patient by CareLink ID, stop caring | `GET /connections`, `POST /connections`, `POST /connections/{id}` |
| Caregiver, Coordinator | Patient page: overview, alerts (acknowledge), dose history, BP and glucose, medicines, notes | `/patients/{id}/profile, summary, doses, readings, schedules`, `/connections/{id}/alerts`, `.../ack`, `/connections/{id}/notes` |
| Admin | Accounts (enable/disable), assign coordinator, activity log | `/admin/accounts`, `/admin/assignments`, `/admin/activity` |
| All portal roles | Model lab: the synthetic model explained in plain words, with an honest verdict | `GET /research/synthetic-example` |

Records open only after the patient approves the connection in the app. Admins never see health records.

## Folder map

```
src/app/
  core/        config, typed API models, ApiService (every endpoint), auth service, interceptor, guards, error text, dates
  features/
    auth/      login, register (caregiver), shared two-column layout
    shell/     side menu + sign out
    patients/  dashboard, first-visit guide, patient page and its 6 panels
    admin/     accounts, assignments, activity
    research/  model lab
  shared/      trend-chart (SVG line chart), icon, toast messages, skeleton loaders, display helpers
```

## Design rules followed

- The API is the source of truth. The portal does not calculate adherence, risk or alerts; it shows what the API returns.
- Every alert shows why it exists. The model page states it is synthetic and never triggers alerts.
- The human decides. Nothing in the portal changes care.
- Token kept in `sessionStorage` (cleared when the tab closes). Sent only to the CareLink API. A 401 signs the user out.
- Patient accounts are refused on the portal and their new session is closed at once.
- No real patient data, tokens or secrets in the code.
