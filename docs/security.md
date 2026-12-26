# GovMatch Security Design & Threat Model

This document outlines the security architecture, threat model, and defense-in-depth controls implemented in GovMatch.

---

## 1. Threat Model & Mitigations

| Threat | Risk Level | Mitigation Strategy | ADR / Finding Reference |
|:---|:---:|:---|:---:|
| **Unauthorized Access & Default Accounts** | Critical | Removed `/auth/gmail-signin` backdoor and `get_or_create_default_candidate`. Mandatory session verification on all candidate endpoints. | A1, A2 |
| **Multi-Tenant Data Leakage** | Critical | Scoped queries by `user_id`. A user cannot read, update, or export another candidate's profile or results. | A5 |
| **Cross-Site Scripting (XSS)** | Critical | Jinja2 autoescaping enabled (`autoescape=True`). Content Security Policy (CSP) restricts unsafe script execution. | B1 |
| **Session Hijacking & Replay** | High | Cryptographic session tokens (`secrets.token_urlsafe(32)`). Server-side `UserSession` table tracks active sessions. Immediate revocation on logout or password change. | A4, A9, ADR-0004 |
| **OTP & Password Reset Brute-Force** | High | OTP attempts capped at 5 across all resends; constant-time `secrets.compare_digest`. Reset tokens stored as SHA-256 hashes with 15-minute expiry. | A3, A7, ADR-0005 |
| **Account Enumeration Timing Attacks** | Medium | Registration and forgot-password endpoints respond with uniform HTTP 303 redirects and identical user messaging. | A10, ADR-0005 |
| **Open Redirections & Phishing** | High | URL parse validation ensures `next` parameters are strictly relative paths (`/dashboard`). Absolute URLs and scheme-relative URLs are rejected. | A11 |
| **SSRF / Unsafe PDF Scraping** | High | Official domain allow-listing (`*.gov.in`, `*.nic.in`, `ibps.in`). Strict TLS verification. `%PDF` magic byte check before disk writes. 50MB ceiling. | D7, ADR-0003 |

---

## 2. Authentication & Session Architecture

### Session Lifecycle
1. **Creation**: Upon successful password or OAuth verification, a cryptographically secure random session token is generated (`secrets.token_urlsafe(32)`).
2. **Server Verification**: The token is stored in the database in `UserSession` with `is_active = True` and linked to `request.session["session_token"]`.
3. **Per-Request Check**: Every protected request queries `UserSession` to verify that `is_active` remains true and the token has not expired.
4. **Instant Revocation**:
   - Calling `/auth/logout` sets `UserSession.is_active = False`.
   - Modifying account password or resetting credentials immediately marks all active sessions for that user inactive.

### Cookie Hardening & Session Lifecycle
Cookies are configured with:
- `httponly=True`: Prevents client-side scripts from accessing cookies.
- `samesite="lax"`: Mitigates CSRF attacks while allowing top-level navigation.
- `secure=True` (in production): Transmitted exclusively over TLS/HTTPS via `https_only`.
- `max_age=28800`: 8-hour cookie lifespan to prevent indefinite session persistence.
- **Mandatory Session Token Validation**: Any session cookie missing a valid `session_token` in the database `UserSession` table is immediately rejected, cleared, and redirected to login.
- **Password Reset Expiration**: Reset tokens expire in 15 minutes, are single-use, hashed via SHA-256, and never retained in session state.
- **OTP Protection**: Verification codes are purpose-bound, rate-limited by a 30-second resend cooldown, and capped at 5 attempts before lock-out.

---

## 3. Cryptography & Password Security

- **Password Hashing**: PBKDF2 with HMAC-SHA256 using 600,000 iterations (OWASP recommendation).
- **Password Length Bounds**: Bounded between 8 and 128 characters to protect against CPU exhaustion DoS attacks.
- **Constant-Time Comparison**: `secrets.compare_digest` prevents timing attacks on OTP codes and reset tokens.

---

## 4. Ingestion Network Security & Sandboxing

- Scrapers reject any download target outside official government domains (`*.gov.in`, `*.nic.in`, `ibps.in`).
- Scrapers never disable SSL verification (`verify=True`).
- Downloaded files are inspected for `%PDF` magic bytes at offset 0 before being saved to storage.

