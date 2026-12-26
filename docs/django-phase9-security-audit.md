# Phase 9 initial audit (recorded before implementation)

Baseline: `733b93af2307ca4cbefcbf6970d4b02f4d039be1`, branch
`django-migration`, initially clean. Phase 8 commit is HEAD. Reviewed Phase 8
report/operations, earlier phase reports and preserved handoff/audits, Django
settings/middleware/routes/models/services/forms/admin/tests/migrations, ingestion
and private PDF handling, mail outbox, CI and release tooling. No Git remote is
configured; remote Actions cannot be triggered through this repository as-is.

The findings below are source-backed audit findings, not claims that all exploits
have already been reproduced. Regression tests will establish the final fixes.

| ID | Severity / evidence before changes | Planned correction and proof |
| --- | --- | --- |
| P9-01 | High: requirements pin Django 5.0; installed 5.0.14 is outside supported branches | Upgrade existing Django dependency to security-patched 5.2 LTS; isolate the verification interpreter, run all parity/regression checks; add no new library |
| P9-02 | High: production accepts explicit DEBUG=true and wildcard ALLOWED_HOSTS; HTTPS redirect/HSTS/trusted-origin/proxy/static deployment configuration is incomplete | Fail closed for unsafe production configuration; explicit trusted origins/proxy/TLS/DB configuration; deployment checks and collected-static request tests |
| P9-03 | High: default AdminSite permits any active staff; UserAdmin exposes writable privilege fields; Alert admin lacks the recruitment role/verified checks | Global active+verified+admin-role staff gate; ordinary reviewers cannot mutate account security or grant themselves privileges; permission regressions |
| P9-04 | High: email-change OTP is bound to user/purpose, but target email exists only in each session; concurrent sessions can mix destination and code | Persist OTP destination, verify exact target/purpose/expiry under the user row lock; cross-session destination regression |
| P9-05 | High: OTP issuance resets attempts on repeated password login/registration; resend cooldown is not locked; expiry/purpose checks occur before locking | Atomic challenge issuance/consumption, preserved live-window attempt caps and cooldown; concurrent/re-issued/expired OTP regressions |
| P9-06 | High: auth throttles are process-local and check/record are separate; separate workers can bypass limits | PostgreSQL-backed hashed, bounded-window atomic reservations; multiple-instance/concurrent reservation tests; no cache service dependency |
| P9-07 | High: configured Django password validators are not called by registration/reset/change forms | Apply configured validation with usable error messages; weak/common/numeric password tests and existing journey regression |
| P9-08 | High: Google callback signs in directly even when account has email 2FA enabled; inactive account/schema/error handling needs checks | Enforce factor/active-account policy for OAuth, bounded verified identity fields and safe failure; mocked OAuth tests only |
| P9-09 | Medium: authenticated/private responses and reset pages have no general no-store/referrer policy; eligibility logger.exception can include DB exception values | Private cache/referrer headers, sanitized operational logging and production health/error responses; injected-secret/log and response tests |
| P9-10 | High reliability: email claims have no unique claim token; manual reset can let an older worker finalize a newer claim; no audited recovery command | Claim UUID and compare-and-set completion; stale-claim inspection/recovery with explicit operator evidence and worker-stopped/not-delivered confirmations; crash/race/no-send recovery tests |
| P9-11 | Performance: dashboard materializes every matching joined result before pagination even without classification filters | SQL pagination for the common path, decorate only page rows; demonstrate LIMIT and bounded queries with large histories; preserve legacy display classifier behavior |
| P9-12 | Medium: package secret-path filtering is case sensitive and build overwrites destination before successful inspection | Case-insensitive exclusions and atomic verified ZIP replacement; synthetic secret/failed-build preservation tests |
| P9-13 | Operations: default Django test runner drops its test database and transaction tests issue TRUNCATE | Use a fresh isolated retained verification database, keepdb and DELETE-only test fixture cleanup with guarded target/SQL; never drop/truncate/overwrite an existing database |

| P9-14 | High: stock Django Admin password login bypasses the custom login OTP and rate limiter | Route all admin logins through the same candidate/admin authentication flow; revoke tracked sessions on admin logout; direct admin password-login regression |

## Existing controls confirmed for regression coverage

Candidate profile/evaluation/tracking/alerts querysets are owner-scoped. Tracking
and evaluation use a shared profile-first lock order. Mutating candidate/review
routes use POST and CSRF middleware. Templates use default escaping; no application
mark_safe/autoescape-off rendering was found. ORM lookups are parameterized; raw
ingestion SQL is fixed PostgreSQL advisory-lock SQL. Public recruitment excludes
pending/rejected records; administrative preview uses explicit permissions.
Private PDF paths, bounded downloads, official links, parsed PDF validation and
streaming responses already have targeted security coverage. Preserve those
controls and the eligibility rules; do not replace them merely for style.

## Boundaries and deployment evidence

All 100 protected artifacts, original SQLite/PDFs/golden labels, original oracle,
parity tools and reference snapshots must remain byte-for-byte unchanged. No Phase
10 import, automatic schedule, real email, live government crawl or database drop/
truncate is authorized. Additive application migrations will first be tested on a fresh isolated
verification database, then applied to Django PostgreSQL only after their preflight
guards and regression tests pass. No existing database is dropped, truncated or
overwritten; migration checks must report actual success or an explicit blocker.

The existing Django dependency upgrade is justified by the vendor's supported
release policy and [2 December 2026 security release](https://www.djangoproject.com/weblog/2026/dec/02/security-releases/).
[Supported release information](https://www.djangoproject.com/download/) identifies
5.2 as LTS. Real SMTP, live OAuth, TLS termination, production backups/restore and
remote Actions remain separate operational evidence; local mocks cannot establish
production readiness.

## Final disposition

P9-01 through P9-14 are addressed in the maintained Django implementation and
verification/release tooling. The stock-admin-login finding was added during
implementation review, after the initial thirteen findings. The original oracle,
rules and frozen artifacts were not altered. See the
[completion report](django-phase9-report.md) for individual fixes, file inventory,
actual test counts, intermediate failures and remaining operational prerequisites.

Regression coverage is in `accounts/test_hardening.py`,
`config/test_hardening.py` and `notifications/test_recovery.py`, alongside the
unchanged previous application security/parity suites. Production defaults and
failure rejection, shared throttling/OTP races, email-target binding, password
policy, OAuth/administrator boundaries, sensitive-response/log handling, UUID
claims/recovery, SQL pagination and release preservation all have executable
regressions. The verification SQL guard itself is tested without forwarding
prohibited SQL to PostgreSQL. Existing registration recovery-email behavior and
anti-enumeration responses are preserved.

The Windows real-symlink test remains skipped for unavailable host privileges;
remote Linux CI and live SMTP/OAuth/TLS/backup restoration remain unverified.
This is a local hardening/regression result, not production certification. The
[operations guide](django-phase9-operations.md) defines deployment prerequisites
and the explicit operator procedure for ambiguous email delivery.
