
from urllib.parse import urlencode

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from fastapi.responses import RedirectResponse

from sqlalchemy.orm import Session

from app.database import get_db
from app.core.rate_limit_route import (
    RateLimitedAuthRoute,
)

from app.core.social_config import (
    SocialProviderUnavailableError,
    get_google_browser_config,
    get_google_native_config,
    get_facebook_config,
    get_facebook_browser_config,
)

from app.core.social_identity import (
    InvalidSocialIdentityError,
)

from app.core.social_tokens import (
    is_valid_social_token,
)

from app.schemas.social_auth import (
    SocialProviderStatus,
    SocialProvidersResponse,
    SocialStartRequest,
    SocialStartResponse,
    SocialExchangeRequest,
    GoogleNativeRequest,
    FacebookNativeRequest,
)

from app.schemas.user import UnifiedTokenResponse

from app.services.google_browser_service import (
    build_google_authorization_url,
    exchange_google_authorization_code,
)

from app.services.social_auth_service import (
    SocialAccountConflictError,
    SocialAccountUnavailableError,
    authenticate_native_patient,
)

from app.services.google_auth_service import (
    verify_native_google_identity,
)

from app.services.facebook_browser_service import (
    build_facebook_authorization_url,
    exchange_facebook_authorization_code,
)

from app.services.facebook_auth_service import (
    verify_facebook_identity,
)

from app.services.social_flow_service import (
    InvalidSocialFlowError,
    start_social_flow,
    claim_social_flow,
    complete_social_flow,
    fail_social_flow,
    exchange_social_flow,
)


router = APIRouter(
    prefix="/auth",
    tags=["Social authentication"],
    route_class=RateLimitedAuthRoute,
)


PRIVATE_HEADERS = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "Referrer-Policy": "no-referrer",
}


MOBILE_CALLBACK_URL = "carelink://auth/callback"


def apply_private_headers(response: Response):
    for name, value in PRIVATE_HEADERS.items():
        response.headers[name] = value


def social_error(
    status_code: int,
    detail: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail=detail,
        headers=PRIVATE_HEADERS,
    )


def mobile_redirect(
    state: str,
    *,
    code: str | None = None,
    error: str | None = None,
) -> RedirectResponse:

    parameters = {"state": state}

    if code is not None:
        parameters["code"] = code

    if error is not None:
        parameters["error"] = error

    return RedirectResponse(
        url=(
            f"{MOBILE_CALLBACK_URL}"
            f"?{urlencode(parameters)}"
        ),
        status_code=303,
        headers=PRIVATE_HEADERS,
    )


def finish_failed_callback(
    db: Session,
    provider: str,
    state: str,
    error: str,
) -> RedirectResponse:

    try:
        fail_social_flow(
            db,
            provider,
            state,
        )

    except InvalidSocialFlowError:
        db.rollback()

    return mobile_redirect(
        state,
        error=error,
    )


@router.get(
    "/providers",
    response_model=SocialProvidersResponse,
)
def get_social_providers(
    response: Response,
):
    apply_private_headers(response)

    try:
        get_google_browser_config()

        google_available = True

    except SocialProviderUnavailableError:
        google_available = False

    try:
        get_google_native_config()

        google_native_available = True

    except SocialProviderUnavailableError:
        google_native_available = False

    try:
        get_facebook_browser_config()

        facebook_available = True

    except SocialProviderUnavailableError:
        facebook_available = False

    try:
        get_facebook_config()

        facebook_native_available = True

    except SocialProviderUnavailableError:
        facebook_native_available = False

    return SocialProvidersResponse(
        google=SocialProviderStatus(
            available=google_available,
            native_available=google_native_available,
        ),
        facebook=SocialProviderStatus(
            available=facebook_available,
            native_available=facebook_native_available,
        ),
    )


@router.post(
    "/social/{provider}/start",
    response_model=SocialStartResponse,
)
def start_provider_authentication(
    provider: str,
    data: SocialStartRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    apply_private_headers(response)

    if provider not in ("google", "facebook"):
        raise social_error(
            404,
            "Unknown authentication provider",
        )

    try:
        if provider == "google":
            config = get_google_browser_config()

            flow = start_social_flow(
                db,
                provider,
                data.code_challenge,
            )

            authorization_url = (
                build_google_authorization_url(
                    config,
                    flow,
                )
            )

        else:
            config = get_facebook_browser_config()

            flow = start_social_flow(
                db,
                provider,
                data.code_challenge,
            )

            authorization_url = (
                build_facebook_authorization_url(
                    config,
                    flow,
                )
            )

    except SocialProviderUnavailableError:
        raise social_error(
            503,
            "Authentication provider unavailable",
        ) from None

    except (
        InvalidSocialFlowError,
        InvalidSocialIdentityError,
    ):
        raise social_error(
            400,
            "Invalid social authentication request",
        ) from None

    return SocialStartResponse(
        authorization_url=authorization_url,
        state=flow.state,
    )


@router.get(
    "/social/{provider}/callback",
    response_class=RedirectResponse,
    status_code=303,
)
def provider_authentication_callback(
    provider: str,
    state: str = Query(
        min_length=43,
        max_length=43,
    ),
    code: str | None = Query(
        default=None,
        max_length=4096,
    ),
    error: str | None = Query(
        default=None,
        max_length=200,
    ),
    db: Session = Depends(get_db),
):
    if provider not in ("google", "facebook"):
        raise social_error(
            404,
            "Unknown authentication provider",
        )

    if not is_valid_social_token(state):
        raise social_error(
            400,
            "Invalid social authentication flow",
        )

    try:
        flow = claim_social_flow(
            db,
            provider,
            state,
        )

    except InvalidSocialFlowError:
        raise social_error(
            400,
            "Invalid social authentication flow",
        ) from None

    if error is not None:
        return finish_failed_callback(
            db,
            provider,
            state,
            (
                "cancelled"
                if error == "access_denied"
                else "unavailable"
            ),
        )

    if not code:
        return finish_failed_callback(
            db,
            provider,
            state,
            "unavailable",
        )

    try:
        if provider == "google":
            config = get_google_browser_config()

            identity = (
                exchange_google_authorization_code(
                    config,
                    flow,
                    code,
                )
            )

        else:
            config = get_facebook_browser_config()

            identity = (
                exchange_facebook_authorization_code(
                    config,
                    flow,
                    code,
                )
            )

        handoff = complete_social_flow(
            db,
            state,
            identity,
        )

    except SocialAccountConflictError:
        return finish_failed_callback(
            db,
            provider,
            state,
            "email_in_use",
        )

    except (
        InvalidSocialFlowError,
        SocialAccountUnavailableError,
    ):
        return finish_failed_callback(
            db,
            provider,
            state,
            "account_unavailable",
        )

    except (
        InvalidSocialIdentityError,
        SocialProviderUnavailableError,
    ):
        return finish_failed_callback(
            db,
            provider,
            state,
            "unavailable",
        )

    return mobile_redirect(
        state,
        code=handoff,
    )


@router.post(
    "/social/exchange",
    response_model=UnifiedTokenResponse,
)
def exchange_provider_authentication(
    data: SocialExchangeRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    apply_private_headers(response)

    try:
        result = exchange_social_flow(
            db,
            data.state,
            data.code.get_secret_value(),
            data.code_verifier.get_secret_value(),
        )

    except InvalidSocialFlowError:
        raise social_error(
            401,
            "Invalid or expired social authentication flow",
        ) from None

    return result.to_response()

@router.post(
    "/social/google/native",
    response_model=UnifiedTokenResponse,
)
def authenticate_google_native(
    data: GoogleNativeRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    apply_private_headers(response)

    try:
        identity = verify_native_google_identity(
            data.id_token.get_secret_value()
        )

        result = authenticate_native_patient(
            db,
            identity,
        )

    except SocialProviderUnavailableError:
        raise social_error(
            503,
            "Authentication provider unavailable",
        ) from None

    except SocialAccountConflictError:
        raise social_error(
            409,
            "email_in_use",
        ) from None

    except SocialAccountUnavailableError:
        raise social_error(
            403,
            "account_unavailable",
        ) from None

    except InvalidSocialIdentityError:
        raise social_error(
            401,
            "Invalid Google identity",
        ) from None

    return result.to_response()


@router.post(
    "/social/facebook/native",
    response_model=UnifiedTokenResponse,
)
def authenticate_facebook_native(
    data: FacebookNativeRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    apply_private_headers(response)

    try:
        identity = verify_facebook_identity(
            data.access_token.get_secret_value()
        )

        result = authenticate_native_patient(
            db,
            identity,
        )

    except SocialProviderUnavailableError:
        raise social_error(
            503,
            "Authentication provider unavailable",
        ) from None

    except SocialAccountConflictError:
        raise social_error(
            409,
            "email_in_use",
        ) from None

    except SocialAccountUnavailableError:
        raise social_error(
            403,
            "account_unavailable",
        ) from None

    except InvalidSocialIdentityError:
        raise social_error(
            401,
            "Invalid Facebook identity",
        ) from None

    return result.to_response()
