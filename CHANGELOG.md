# Changelog

All notable changes to GovMatch are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-11-04

### Audit Remediation Milestone — All 36 Findings Resolved & Verified
This release executes the complete **GovMatch Remediation and Documentation Plan** and the independent audit gap closures based on the GovMatch v0.1 Security and Integrity Audit (31 Oct 2026). All 36 audit findings across Phases 0 through 4 plus all 10 independent verification failure cases are fully remediated, verified in runtime, and backed by 92 automated regression tests (100% passing).

### Gap Closure & Verification Highlights (04 Nov 2026)
- **Multi-Tenant Profile Isolation (A5):** Fixed `/settings/download-data` returning the first profile in the database; users without a profile receive clean `null` data. Eliminated orphan profile adoption fallback across all routes.
- **Alert Route Security (A5):** Enforced mandatory authentication on `/alerts/` and `/alerts/dismiss-all`, preventing unauthorized dismissals.
- **Strict Session Token Enforcement (A9):** Starlette session cookies without a valid, server-side verified `session_token` in `UserSession` are immediately rejected.
- **Cryptographic Secret Rotation (A4):** Replaced default example session key with a cryptographically generated 256-bit secret; configured production startup refusal for default template secrets.
- **OTP Hardening & Purpose Binding (A7):** OTPs are hashed with SHA-256 before storage in the database (never plain text) and strictly bound to their intended verification purpose.
- **CSRF Defense-in-Depth (A11):** Implemented Origin header validation for all mutating HTTP requests (POST, PUT, DELETE, PATCH) blocking cross-origin form submissions.
- **Eligibility Engine Soundness (ADR-0001, C1, C2, C4, C5):**
  - Recruitment notices missing qualification data evaluate to `Check`, never `Eligible`.
  - Replaced ambiguous ladder acronyms with context-anchored matches to eliminate English collisions on words like `"must be"` and `"contact me"`.
  - Implemented unit-aware experience comparisons (parsing `"months"` vs `"years"`).
  - Enforced whole-word boundaries on branch matching to prevent false positives on disciplines like `"Botany"` and `"Metallurgy"`.
  - Restricted automatic CGPA-to-percentage conversions; CGPA without explicit user percentage yields `Check`.
  - Ex-servicemen exceeding category limits return `Check` requiring exact military service duration per DoPT rules rather than guessing a flat +3 years.
  - SC/ST candidates within 5% of minimum qualifying marks receive proper marks relaxation evaluation.
- **Scraper Network & Robots.txt Compliance (D7):** Replaced browser impersonation headers with official `GovMatch-Bot/0.2` User-Agent; enabled TLS verification (`verify=True`) across all scrapers; added standard `robots.txt` compliance checking via `urllib.robotparser`.
- **Admin Review Queue Safety (E5):** Fixed instance method invocation on post approval to safely recalculate eligibility across active candidate profiles without crashes.
- **Database & Migration Sync (E1, E2):** Stamped `govmatch.db` to Alembic head (`0024040e2f98`), consolidated Alembic configuration at root, and enforced SQLite foreign key pragmas.
- **Test Suite Completeness:** 92 automated regression tests across 13 test suites covering all 36 findings with exact, traceable function names.

### Phase 0 — Security & Stop the Bleeding
- **A1:** Removed unauthenticated Gmail sign-in shortcut (`/auth/gmail-signin`).
- **A2:** Removed `get_or_create_default_candidate` backdoor; enforced strict authentication for all candidate routes.
- **A3:** Secured password reset tokens with SHA-256 hashing, 15-minute expiry, and single-use invalidation.
- **A4:** Removed insecure fallback `SESSION_SECRET`; enforced cookie flags (`httponly=True`, `samesite="lax"`, conditional `secure`).
- **A6:** Enforced admin role requirement for notification creation; blocked unsafe external URL schemes (`javascript:`, `data:`, `file:`).
- **A11:** Fixed open redirect vulnerabilities on `next_url` parameter; enforced valid status enums.
- **B1:** Enabled Jinja2 autoescaping (`autoescape=True`) to prevent cross-site scripting (XSS).
- **D1:** Removed invented age defaults (18/30 years) and invented pay scale fallbacks.
- **E3:** Cleaned repo of hardcoded secrets; added `.env` to `.gitignore` and created `.env.example`.
- **E5:** Fixed broken admin route references and restricted admin views to authorized admin accounts.
- **E7:** Repaired flawed test assertions that encoded incorrect business logic.

### Phase 1 — Authentication & Multi-User Isolation
- **A5:** Implemented user data ownership; isolated `CandidateProfile` and `EligibilityResult` queries strictly by authenticated `user_id`.
- **A7:** Added OTP brute-force protection capping failed attempts at 5 across all resends with `secrets.compare_digest`.
- **A8:** Added CSRF state parameter validation for OAuth flows.
- **A9:** Implemented server-side session tracking (`UserSession`) with immediate database invalidation upon logout or password change.
- **A10:** Hardened registration and forgot-password endpoints with uniform HTTP 303 responses against account enumeration; bounded password length to 128 chars.
- **A12:** Modularized email delivery via `EmailService` with `ConsoleEmailService`, `MockEmailService`, and `SMTPEmailService`.

### Phase 2 — Eligibility Engine Soundness
- **C1:** Implemented 6-tier Ordered Education Ladder hierarchy (10th=1 to Doctorate=6) per ADR-0002.
- **C2:** Replaced substring matching with word-boundary regexes `\b` for experience, gender, and state restrictions.
- **C3:** Implemented ADR-0001 ("Unknown is never Eligible"): missing or unverified education caps verdict at `check`.
- **C4:** Corrected official DoPT age relaxations (OBC +3, SC/ST +5, PwD Gen +10, PwD OBC +13, PwD SC/ST +15, Ex-Servicemen +3).
- **C5:** Incomplete candidate profiles now return `check` instead of false negative `not_eligible`.
- **C6:** Added verbatim source clause verification matching `source_clause` against raw notification text before rendering.
- **C7:** Implemented criteria SHA-256 hashing; criteria modifications or corrigenda invalidate stale results immediately.

### Phase 3 — Ingestion Pipeline Integrity
- **D2:** Added context-anchored age table parsing ("Age as on" cut-off date, rejection of invalid ranges `min >= max`).
- **D3:** Context-anchored short degree acronyms (`B.E.`, `M.E.`, `B.A.`, `M.A.`) to prevent matching ordinary English words.
- **D4:** Removed arbitrary 5-post extraction limit; implemented multi-post localized section parsing.
- **D5:** Excluded reservation quota percentages (e.g. 27% OBC, 40% PwD) from qualifying marks extraction per ADR-0003.
- **D6:** Notifications with missing application deadlines cap verdicts at `check`; expired posts flagged as `not_eligible`.
- **D7:** Scraper security: enforced TLS certificate verification, official domain allow-listing, `%PDF` magic byte checks, and 50MB file size limits.
- **D8:** Implemented document type classifier in `app/ingestion/classifier.py` filtering out exam results and admit cards.
- **D9:** Added per-notification transaction rollback and offloaded PDF processing via `asyncio.to_thread`.

### Phase 4 — Operations, Data Integrity & Quality
- **E1:** Added database `UniqueConstraint("profile_id", "post_id")`, foreign keys, and SQLite `PRAGMA foreign_keys=ON`.
- **E2:** Relocated `alembic.ini` to project root and bound `app/alembic/env.py` to `SQLModel.metadata`.
- **E4:** Introduced Pydantic form validation models in `app/schemas/forms.py` with strict numeric and date constraints.
- **E6:** Timezone utilities in `app/timezone.py` for Asia/Kolkata (IST); empty fields render cleanly as blank without placeholder fallback.

