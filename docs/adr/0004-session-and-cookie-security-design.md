# ADR 0004: Session and Cookie Security Design

## Status
Accepted

## Context
In GovMatch v0.1:
1. **Weak / Hardcoded Secrets (A4):** The session secret defaulted to a hardcoded string `"dev-secret-change-in-production"` if `SESSION_SECRET` was omitted from `.env`.
2. **Insecure Cookie Flags (A4):** Cookies were set without `httponly`, `samesite="lax"`, or conditional `secure` flags.
3. **Session Revocation Inability (A9):** Sessions were client-side JWT-like cookies without server-side verification. Logging out merely deleted the cookie client-side, but previously issued session tokens remained valid until cryptographic expiration. Furthermore, password changes did not invalidate existing active sessions across other devices.
4. **OAuth CSRF State Vulnerability (A8):** OAuth authentication lacked state verification, risking login CSRF.
5. **Open Redirects (A11):** Unvalidated `next` / `next_url` query parameters allowed redirection to arbitrary external phishing domains.

## Decision
We enforce a secure server-verifiable session management architecture:
1. **Mandatory Production Secrets:**
   - In production (`ENVIRONMENT=production`), the application refuses to start if `SESSION_SECRET` is unset, too short (< 32 characters), or matches known default values.
2. **Hardened Cookie Policy:**
   - `httponly=True` prevents JavaScript access to cookies via XSS.
   - `samesite="lax"` prevents cross-site request forgery while permitting top-level navigation.
   - `secure=True` is enforced in production to ensure cookies transit only over HTTPS.
3. **Server-Side Session Verification & Active Revocation (`UserSession`):**
   - Each authenticated session creates an active `UserSession` record in the database with a cryptographically secure random token (`secrets.token_urlsafe(32)`).
   - Every incoming authenticated request resolves and checks `UserSession.is_active` against the database.
   - On user logout, the specific session is deactivated (`is_active = False`).
   - On password reset or security-critical events, all active sessions belonging to the `user_id` are revoked (`UserSession.is_active = False`).
4. **OAuth CSRF State Protection:**
   - Google OAuth flows generate a secure transient CSRF `state` parameter stored in the user's session and verified on callback before exchanging the authorization code.
5. **Safe Redirect Allow-Listing:**
   - Redirection targets are validated using URL parsing: relative paths (`/dashboard`) are accepted, while absolute external URLs (`https://evil.com`) or scheme-relative paths (`//evil.com`) are rejected and safely redirected to `/dashboard`.

## Consequences
- **Positive:** Guarantees instant revocation on logout, prevents token replay attacks after credential change, and completely closes audit findings A4, A8, A9, and A11.
- **Traceability:** Verified by `tests/test_phase0_security_regression.py` and `tests/test_phase1_auth_isolation.py`.

