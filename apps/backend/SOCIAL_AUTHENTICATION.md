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


---

## 12. Facebook Authentication

CareLink supports classic Facebook Login through
browser-based OAuth and native access-token authentication.

Both authentication methods reuse the existing social
identity, patient account resolution, authentication
session and refresh-token infrastructure.

### Provider Configuration

| Variable | Purpose |
|---|---|
| FACEBOOK_APP_ID | Trusted Meta application identifier |
| FACEBOOK_APP_SECRET | Confidential application secret |
| FACEBOOK_GRAPH_VERSION | Configured Graph API version |
| PUBLIC_API_URL | Public HTTPS backend origin for browser callbacks |

RENDER_EXTERNAL_URL may be used as the public origin
fallback.

Native authentication does not require a public callback
URL. Browser authentication requires a valid HTTPS origin.

Provider credentials must remain outside version control.

### Facebook Browser Authentication

1. The client generates a PKCE verifier and challenge.
2. The backend creates a persistent authentication flow.
3. The backend returns a Facebook authorization URL.
4. The patient authenticates with Facebook.
5. Facebook redirects to the backend callback.
6. The backend validates and claims the authentication state.
7. The authorization code is exchanged for an access token.
8. The access token and associated profile are verified.
9. The patient account is resolved or created.
10. A short-lived, single-use handoff code is generated.
11. The client exchanges the handoff using its PKCE verifier.
12. CareLink issues its own authenticated session.

Facebook browser authentication uses the existing CareLink
state and PKCE-protected handoff mechanisms.

Google-specific provider nonce and provider-side PKCE
parameters are not assumed to be supported by Facebook.

### Facebook Native Authentication

Endpoint:

POST /auth/social/facebook/native

Request:

```json
{
    "access_token": "<facebook-user-access-token>"
}
```

The backend validates the provider access token before
resolving the patient account and issuing CareLink
authentication credentials.

The response follows the existing UnifiedTokenResponse
contract.

Client-supplied identity information and role selection
are not accepted.

### Facebook Identity Verification

The backend performs the following checks:

- Access token format and length.
- Graph API token validity.
- Trusted Facebook application identifier.
- USER token type.
- Provider user identifier.
- Token expiration.
- Data access expiration.
- Profile identifier consistency.
- Valid profile email address.

The Graph API profile request includes an HMAC-SHA256
appsecret_proof derived from the access token and
application secret.

Facebook identity verification uses the provider subject
as the stable identity identifier.

The provider email is not treated as proof of ownership
of an existing CareLink account.

Automatic account linking through matching email addresses
is prohibited.

### Account Continuity

Facebook browser and native authentication resolve the
same CareLink patient account when the verified provider
subject is identical.

Separate successful authentication attempts create
independent CareLink sessions.

Inactive accounts and non-patient roles are rejected
through the existing shared authentication policies.

---

## 13. Unified Social Authentication API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /auth/providers | Provider availability |
| POST | /auth/social/{provider}/start | Start browser authentication |
| GET | /auth/social/{provider}/callback | Process provider callback |
| POST | /auth/social/exchange | Exchange one-time handoff |
| POST | /auth/social/google/native | Google native authentication |
| POST | /auth/social/facebook/native | Facebook native authentication |

Supported providers:

- Google.
- Facebook.

Browser and native provider availability are evaluated
independently.

The complete backend OpenAPI inventory contains 38
operations, comprising 13 public and 25 protected
operations.

### Native Authentication Errors

| Status | Meaning |
|---|---|
| 401 | Invalid provider identity |
| 403 | Account unavailable or unauthorized role |
| 409 | Existing email conflict |
| 422 | Invalid request structure |
| 503 | Provider unavailable |

Provider error details and confidential credentials are
not returned to clients.

---

## 14. Outbound HTTP Logging Security

HTTP logging configuration is centralized in:

app/core/access_logging.py

Application initialization configures both incoming
Uvicorn access logging and outbound HTTP logging.

Routine HTTPX request logging and HTTPCore debug logging
are suppressed by configuring their logging levels to
WARNING.

This reduces the risk of exposing sensitive OAuth query
parameters through standard application logs.

External proxies, monitoring services, custom loggers and
deployment-specific logging configurations require
independent verification.

---

## 15. Facebook Local Acceptance Results

Verification date: 17 December 2026.

| Verification | Result |
|---|---|
| Facebook configuration | 26 passed |
| Facebook token verification | 67 passed |
| Facebook native API | 23 passed |
| Facebook browser service | 33 passed |
| Facebook end-to-end pipeline | 12 passed |
| API security and compatibility | 159 passed |
| Incoming and outbound HTTP logging | 11 passed |
| Combined social authentication regression | 815 passed |
| Complete backend regression | 2113 passed |

Complete regression duration: 139.30 seconds.

The test categories overlap and must not be added
together as independent test totals.

Additional verification:

- Python compilation completed successfully.
- No broken package requirements.
- Git diff validation passed.
- Current Alembic revision: 239dc8dc03e2.
- Current revision matches the migration head.
- No new upgrade operations detected.
- No additional database migration required.

PostgreSQL test database cleanup:

| Table | Remaining records |
|---|---|
| users | 0 |
| social_identities | 0 |
| social_flows | 0 |
| auth_sessions | 0 |
| auth_refresh_tokens | 0 |

The Facebook end-to-end tests exercise the actual
backend authentication pipeline using simulated external
Graph API responses.

These results establish local functional and security
acceptance, not live Meta provider acceptance.

---

## 16. Remaining Social Authentication Considerations

The following remain outside the current local
acceptance milestone:

- Live Google and Facebook provider verification.
- Production provider credentials and configuration.
- Supported Graph API version selection.
- Flutter native SDK compatibility.
- Mobile deep-link verification.
- Facebook Limited Login token support.
- Facebook accounts without profile email addresses.
- Provider tokens without positive expiration timestamps.
- Authentication rate limiting.
- Expired authentication flow cleanup.
- Concurrent first-time social account creation review.
- Account deletion and authentication lock-order review.
- Deployment-specific credential logging verification.

Native provider bearer tokens may remain reusable until
provider expiration or revocation.

Facebook provider error classification may require
refinement using actual provider error responses.

No claim of production readiness or regulatory compliance
is made by this local acceptance milestone.

## Social Authentication Rate Limiting

Google and Facebook authentication routes are protected by persistent
database-backed rate limits.

Browser authentication start and callback operations share their
respective limits across providers. Native Google and Facebook
authentication share a separate allowance.

Throttled requests return HTTP 429 with a Retry-After header.
Unavailable rate limiting infrastructure returns HTTP 503.

Throttled browser callbacks return a JSON error response rather than
redirecting to the mobile application.

Clients should respect Retry-After and avoid immediate automatic retries.

See AUTH_COMPATIBILITY.md for default limits, configuration,
maintenance behavior and security verification.