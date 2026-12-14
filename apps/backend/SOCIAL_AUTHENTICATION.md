# CareLink — Social Authentication

## 1. Overview

CareLink supports browser-based and native Google authentication through its unified FastAPI backend. Both authentication methods use the same PostgreSQL user accounts, social identities, access tokens, refresh tokens and session management infrastructure.

Social authentication is restricted to active patient accounts. Facebook authentication is reserved for a subsequent implementation milestone.

## 2. Supported Authentication Methods

### Browser Authentication

- OAuth 2.0 authorization code flow.
- PKCE using SHA-256.
- Server-generated state and nonce.
- Persistent authentication flow records.
- Fixed mobile callback destination.
- Short-lived, single-use authentication handoff.
- Transactional session creation.

### Native Authentication

- Google SDK-issued ID tokens.
- Cryptographic signature verification.
- Exact server audience validation.
- Explicit native authorized-party allowlist.
- Issuer, expiration and issued-at verification.
- Verified email and provider subject validation.
- Patient-only account registration and authentication.

## 3. API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /auth/providers | Discover configured authentication providers |
| POST | /auth/social/{provider}/start | Start browser authentication |
| GET | /auth/social/{provider}/callback | Process provider callback |
| POST | /auth/social/exchange | Exchange a one-time handoff for session credentials |
| POST | /auth/social/google/native | Authenticate using a native Google ID token |

These endpoints are publicly accessible because they initiate authentication. Successful authentication requires verified provider credentials and satisfaction of the applicable security checks.

## 4. Browser Authentication Contract

The client generates a PKCE verifier and submits its SHA-256 challenge to the start endpoint.

The backend returns an authorization URL and state value. After successful provider authentication, the backend redirects to:

`carelink://auth/callback`

The redirect contains the state and a short-lived handoff code, or a controlled error identifier.

The client exchanges the state, handoff code and original PKCE verifier for CareLink session credentials.

Browser authentication flows expire after 600 seconds. Successful authentication handoff codes expire after 90 seconds.

Access tokens and refresh tokens are never included in the callback URL.

## 5. Native Authentication Contract

Endpoint:

`POST /auth/social/google/native`

Request:

```json
{
    "id_token": "google-issued-id-token"
}
```

Successful authentication returns the existing unified authentication response containing:

- Access token.
- Compatibility token alias.
- Bearer token type.
- Refresh token.
- Session identifier.
- Session expiration.
- Unified user profile.

The client cannot supply its own account role, provider subject, email address or account permissions.

## 6. Environment Configuration

| Variable | Purpose |
|---|---|
| GOOGLE_CLIENT_IDS | Trusted Google token audiences |
| GOOGLE_CLIENT_ID | Server OAuth client identifier |
| GOOGLE_CLIENT_SECRET | Browser authorization code exchange |
| GOOGLE_NATIVE_CLIENT_IDS | Trusted native authorized-party identifiers |
| PUBLIC_API_URL | Public HTTPS backend origin |
| RENDER_EXTERNAL_URL | Fallback public backend origin |

Native authentication does not require the browser client secret.

Native client identifiers must be explicitly configured and different from the server client identifier.

Unconfigured authentication methods remain unavailable. Provider availability reports local configuration readiness rather than confirmed external service connectivity.

Actual credentials must be stored securely and must never be committed to Git.

## 7. Account Resolution and Security

Social identities are identified by their provider and stable provider subject.

Browser and native authentication resolve the same verified Google identity to the same CareLink patient account.

Existing accounts are not automatically linked solely because their email addresses match.

Disabled accounts and non-patient accounts cannot authenticate through these social authentication endpoints.

Social-only accounts do not have usable local passwords.

New native accounts, provider identities and session credentials are created transactionally. Failed session creation rolls back the associated database changes.

Returning patients receive independent authenticated sessions without duplicate user accounts.

## 8. Database Infrastructure

Social authentication uses the following tables:

- users
- social_identities
- social_flows
- auth_sessions
- auth_refresh_tokens

Browser flow states include pending, processing, ready, consumed and failed.

State and handoff tokens are stored as digests. Temporary provider verification material is cleared when applicable flows complete or fail.

PostgreSQL row locking protects callback claims, flow completion and handoff exchanges against concurrent execution.

Current Alembic migration revision:

`239dc8dc03e2`

## 9. Error Handling

Native authentication uses the following response codes:

| Status | Meaning |
|---|---|
| 200 | Successful authentication |
| 401 | Invalid provider identity |
| 403 | Account unavailable |
| 409 | Email already associated with an account |
| 422 | Invalid request |
| 503 | Provider unavailable |

Sensitive provider errors and submitted token values are excluded from client-facing validation responses.

Authentication responses use cache-prevention headers. Social authentication responses additionally use a no-referrer policy.

Standard Uvicorn access logging removes request query strings to reduce accidental exposure of OAuth callback parameters.

## 10. Verification

Local backend acceptance completed on December 14, 2026.

- Full regression: 1,947 passing tests.
- Full regression duration: 133.38 seconds.
- API inventory: 37 operations, including 12 public and 25 protected operations.
- PostgreSQL concurrency: seven tests passed, including five repeated runs.
- Real RSA-2048 signed synthetic token verification.
- Forged signatures and tampered payloads rejected.
- Expired and future-issued tokens rejected.
- Missing and invalid identity claims rejected.
- Browser and native account continuity verified.
- Patient-only access restrictions verified.
- Dependency consistency verified.
- Database migration consistency verified.
- No schema drift detected.
- Test authentication tables verified empty after regression.

Automated cryptographic tests use locally generated signing keys and synthetic certificates. They do not require live Google credentials.

## 11. Remaining Integration Requirements

The Google authentication implementation has passed local automated acceptance. The following requirements remain outstanding before production acceptance:

- Configure actual Google OAuth credentials.
- Verify native authorized-party claims using the real Flutter Google SDK.
- Perform live browser authentication and mobile deep-link testing.
- Verify deployed backend connectivity and HTTPS configuration.
- Implement authentication rate limiting.
- Implement expired authentication flow cleanup.
- Review simultaneous first-time account creation.
- Review account deletion and transaction lock ordering.
- Verify reverse proxy and deployment logging.
- Evaluate native ID token replay mitigation.

Native ID tokens remain bearer credentials that may be replayed while valid. Native authentication does not currently provide the server-nonce-based replay protection used by browser authentication.

Browser authentication may create a verified patient account before the client completes the final handoff exchange.

Local automated acceptance does not establish production readiness or complete frontend integration.