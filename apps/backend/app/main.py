from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from app.api.auth import router as auth_router
from app.api.social_auth import (
    router as social_auth_router,
)
from app.api.medications import router as medications_router
from app.api.grouped_schedules import router as grouped_schedules_router
from app.api.schedules import router as schedules_router
from app.api.adherence import router as adherence_router
from app.api.analytics import router as analytics_router
from app.api.caregivers import router as caregivers_router
from app.api.profile import router as profile_router
from app.api.connections import router as connections_router
from app.api.caregiver_dashboard import (
    router as caregiver_dashboard_router,
)
from app.api.caregiver_alerts import (
    router as caregiver_alerts_router,
)
from app.api.dose_reports import router as dose_reports_router
from app.services.rate_limit_maintenance import (
    rate_limit_lifespan,
)
from app.api.account import router as account_router
from app.api.privacy import router as privacy_router
from app.database import check_database_connection
from app.core.cors import configure_cors
from app.core.validation_errors import (
    request_validation_exception_handler,
)
from app.core.access_logging import (
    configure_access_logging,
    configure_outbound_http_logging,
)
from app.core.openapi import configure_openapi

app = FastAPI(
    title="CareLink API",
    description=(
        "Backend API for medication adherence "
        "and chronic-care coordination."
    ),
    version="0.2.0",
    lifespan=rate_limit_lifespan,
)

configure_access_logging()
configure_outbound_http_logging()

configure_cors(app)

app.add_exception_handler(
    RequestValidationError,
    request_validation_exception_handler,
)

app.include_router(auth_router)
app.include_router(social_auth_router)
app.include_router(profile_router)
app.include_router(account_router)
app.include_router(privacy_router)
app.include_router(medications_router)
app.include_router(grouped_schedules_router)
app.include_router(schedules_router)
app.include_router(adherence_router)
app.include_router(analytics_router)
app.include_router(caregivers_router)
app.include_router(caregiver_dashboard_router)
app.include_router(caregiver_alerts_router)
app.include_router(dose_reports_router)
app.include_router(connections_router)
configure_openapi(app)


@app.get("/")
def root():
    return {
        "message": "Welcome to CareLink API",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "CareLink Backend",
    }


@app.get("/health/db")
def database_health_check():
    try:
        check_database_connection()

        return {
            "status": "healthy",
            "database": "connected",
        }

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        )