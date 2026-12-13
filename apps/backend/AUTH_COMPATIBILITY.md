
# CareLink Unified Authentication Compatibility

## 1. Purpose

CareLink provides a shared authentication backend for
the Flutter mobile application, Angular web portal,
and existing backend API consumers.

The unified implementation preserves legacy request
and response contracts while introducing compatibility
with the mobile and web applications.

All authentication formats use the same user database,
password verification, session management, and
authorization mechanisms.

## 2. Supported Account Roles

| Role | Public Registration | Login | Own Profile |
|---|---|---|---|
| patient | Yes | Yes | Yes |
| caregiver | Yes | Yes | Yes |
| coordinator | No | Yes | Yes |
| admin | No | Yes | Yes |

Coordinator and administrator accounts must be
provisioned through trusted mechanisms.

Public requests cannot assign privileged roles,
override account activation status, or modify
stored account permissions.

## 3. Unified Registration

Endpoint: POST /auth/register

Content-Type: application/json

Example request:

```json
{
  "name": "Example Patient",
  "email": "patient@example.com",
  "password": "ExamplePassword123!",
  "role": "patient"
}
```

Allowed public registration roles:

- patient
- caregiver

Successful registration returns HTTP 201 and
automatically creates an authenticated session.

The response includes:

- access_token
- token
- token_type
- refresh_token
- session_id
- session_expires_at
- user

The token field is a compatibility alias for
access_token.

Account creation, session creation, and refresh token
persistence occur within a shared database transaction.

Duplicate email addresses return HTTP 409.

Invalid requests return sanitized HTTP 422 responses.

## 4. Legacy Registration

Existing registration contracts remain supported.

POST /auth/register creates a patient account when
the legacy request format is used.

POST /auth/register/caregiver creates a caregiver
account.

Example legacy request:

```json
{
  "full_name": "Example User",
  "email": "user@example.com",
  "password": "ExamplePassword123!"
}
```

Legacy registration returns the registered user
profile without automatically issuing authentication
credentials.

## 5. Unified JSON Login

Endpoint: POST /auth/login

Content-Type: application/json

Example request:

```json
{
  "email": "patient@example.com",
  "password": "ExamplePassword123!"
}
```

Successful authentication returns HTTP 200 with
session credentials and the unified user profile.

Invalid credentials and disabled accounts return
a generic HTTP 401 response.

Unexpected JSON fields are rejected.

## 6. Legacy Form Login

Endpoint: POST /auth/login

Content-Type: application/x-www-form-urlencoded

Required fields:

- username
- password

The username field contains the account email address.

Optional OAuth2 form fields remain accepted.

Successful authentication returns:

- access_token
- token_type
- refresh_token
- session_id
- session_expires_at

The legacy response does not include the token
alias or embedded user profile.

## 7. Unified Profile

Endpoint: GET /me

Authorization: Bearer access_token

The response contains:

- id
- full_name
- name
- email
- role
- is_active
- enabled
- created_at

Compatibility aliases:

- name equals full_name
- enabled equals is_active

Profile creation timestamps are normalized to UTC.

The endpoint returns the authenticated user's
current database profile.

Password hashes, refresh tokens, and other
authentication secrets are not exposed.

Successful profile responses disable caching.

## 8. Legacy Profile

Endpoint: GET /auth/me

The existing response field structure is preserved.

Both profile endpoints use the same authentication
dependency and session validation mechanisms.

Profile creation timestamps are consistently
serialized in UTC.

## 9. Session Renewal

Endpoint: POST /auth/refresh

Content-Type: application/json

Example request:

```json
{
  "refresh_token": "<current_refresh_token>"
}
```

Refresh tokens are single-use credentials.

Successful renewal consumes the previous refresh
token and issues a replacement.

Reuse of a consumed refresh token triggers session
revocation.

Clients must replace their stored refresh token
after successful renewal and coordinate concurrent
refresh requests.

The current refresh response uses the existing
TokenResponse contract.

## 10. Security Guarantees

The current implementation includes:

- Secure password hashing.
- Generic invalid-credential responses.
- Session-bound access tokens.
- Hashed refresh token storage.
- Refresh token rotation.
- Refresh token replay detection.
- Active-account verification.
- Database-authoritative account roles.
- Restricted public registration.
- Sanitized request validation errors.
- Authentication response cache controls.
- Protected profile endpoints.
- Transactional authenticated registration.

Authentication alone does not grant access to
another user's medical records.

Resource-specific authorization and consent
requirements remain applicable.

## 11. API Compatibility Summary

| Method | Endpoint | Authentication |
|---|---|---|
| POST | /auth/register | Public |
| POST | /auth/register/caregiver | Public |
| POST | /auth/login | Public |
| POST | /auth/refresh | Refresh token |
| GET | /auth/me | Bearer access token |
| GET | /me | Bearer access token |

The current API inventory contains 32 operations:

- 7 operations without access-token authentication.
- 25 protected operations.

The refresh endpoint requires a valid refresh token
even though it does not require an access token.

## 12. Remaining Integration Work

The following items remain outside the current
registration and login compatibility checkpoint:

- Explicit logout and session revocation endpoints.
- Google authentication.
- Facebook authentication.
- Authentication rate limiting.
- Production account provisioning.
- Account deactivation and reactivation session policy.
- Additional multipart and form-parser edge cases.
- Concurrent registration verification.
- PostgreSQL HTTP-level compatibility verification.
- Flutter authentication integration.
- Angular authentication integration.
- Deployment and end-to-end system acceptance.

Passing local backend tests does not establish
production readiness or clinical validation.


## Logout and Session Revocation

### Endpoint

POST /auth/logout

Authentication:
Authorization: Bearer <access_token>

Accepted request bodies:
- No request body
- Empty JSON object {}
- JSON null

Unexpected fields and invalid request bodies are rejected.

Successful response (HTTP 200):

```json
{
  "signed_out": true
}
```

### Security Guarantees

- Session identity is derived exclusively from verified JWT claims.
- The client cannot select another user's session through request data.
- Logout revokes only the current authentication session.
- Existing access and refresh credentials for that session become unusable.
- Previously rotated credentials cannot restore a revoked session.
- Independent sessions remain active.
- Repeated logout is idempotent while the JWT, account and session lifetime remain valid.
- The original revocation timestamp is preserved.
- Invalid authentication returns a generic HTTP 401 response.
- Unexpected request fields return sanitized HTTP 422 responses.
- Authentication responses use no-store and no-cache headers.
- Patient, caregiver, coordinator and administrator accounts can log out.

### Transactional Concurrency

Session revocation and refresh rotation use consistent database
locking order to serialize changes affecting the same account.

If logout acquires the user lock first, subsequent refresh rotation
is rejected.

If refresh acquires the user lock first, logout subsequently revokes
the session, invalidating the newly issued credentials.

Concurrent logout requests preserve a single revocation timestamp.

PostgreSQL concurrency verification uses independent database
connections and committed synthetic test accounts.

### Client Integration Requirements

Flutter and Angular clients must:

- Send the current access token when requesting logout.
- Stop background refresh operations when logout begins.
- Clear locally stored authentication credentials.
- Prevent delayed refresh responses from restoring local authentication.
- Handle expired access tokens and network failures safely.
- Redirect users to the appropriate unauthenticated screen.

Local credential removal does not guarantee server-side revocation
when the logout request fails.

### Verification

- Transactional revocation tests: 36
- Logout API tests: 24
- Comprehensive logout security tests: 30
- PostgreSQL logout concurrency tests: 12
- Total new tests: 102

### Remaining Limitations

- Concurrent HTTP-level logout and refresh testing remains pending.
- Requests authenticated before revocation may already be in progress.
- Expired access tokens cannot authorize logout.
- Account-wide session revocation is not exposed through this endpoint.
- Permanent revocation following account deactivation requires a
  separate account lifecycle policy.
- Client integration and deployed-environment verification remain pending.
