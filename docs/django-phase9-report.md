# Phase 9 completion report

Date: 15 December 2026 (Asia/Calcutta). Branch: `django-migration`.
Baseline: Phase 8 commit `733b93af2307ca4cbefcbf6970d4b02f4d039be1` was HEAD
and the working tree was clean when the audit began. No work on Phase 10 occurred.

## Audit and fixes

The [security audit](django-phase9-security-audit.md) was written before source
changes. It records thirteen initial findings and the subsequently confirmed
stock-admin-login bypass. Existing ownership, CSRF, escaping, official URL/PDF
validation and locked tracking/reminder behavior were retained.

| Finding | Delivered fix / evidence |
| --- | --- |
| P9-01 | Existing Django dependency upgraded from unsupported 5.0 to `>=5.2.20,<5.3`; isolated verification interpreter actually uses 5.2.20. No new dependency/service added. Runtime/test metadata stays consistent. |
| P9-02 | Reject unsafe production DEBUG, host, secret, TLS, trusted-origin, remote database and private/static-overlap configuration. Explicit proxy trust, HSTS, secure cookies, SMTP encryption, connection health checks and compressed manifest static storage. Settings, HTTPS/header/origin and real collected-static tests pass. |
| P9-03 | Global admin gate requires active/verified/staff/admin-role accounts and existing model permissions. Non-superuser reviewers cannot mutate accounts or see password hashes. Original recruitment permission tests still pass, including 403 denials. |
| P9-04–05 | Locked OTP issuance/consumption binds destination/purpose, checks current expiry, preserves live attempts/expiry/cooldown and clears consumed proof. Cross-session destination and concurrent single-consumption regressions pass. |
| P9-06 | PostgreSQL-backed HMAC throttle reservations shared across processes, with row locking, expiry and fail-closed behavior. Six concurrent connections reserve exactly three allowed attempts in the regression. |
| P9-07 | Configured Django password validators now apply to registration, reset and change; user-aware checks also run under the current user lock for reset/change. Templates explain weak-password rejection. |
| P9-08 | Google callback enforces active account and existing 2FA without resetting its attempt cap, validates bounded verified identity fields/token, and handles identity conflicts safely. Nonempty Google subjects are database-unique; migration stops on duplicates without rewriting accounts. Mocked provider tests pass. |
| P9-09 | Private responses use no-store/private and Cookie variation; auth pages use no-referrer. Production logs suppress exception/request values, production health hides vendor/version and handles database failure with 503; home hides technical status. |
| P9-10 | UUID-fenced outbox completion and audited, locked recovery command. Inspection sends nothing; retries require current claim, old attempt, stopped-worker confirmation, provider nonacceptance confirmation and evidence. Crash, stale claim, terminal resolution and account-deletion regressions pass. |
| P9-11 | Common dashboard path paginates in PostgreSQL; classifications decorate only the page. An 85-record regression executes one joined query with `LIMIT 20`. Legacy classification behavior is preserved. |
| P9-12 | Case-insensitive secret/runtime-path exclusions and a temporary validated ZIP followed by atomic replacement. Failure leaves an existing release intact; non-ZIP/database targets are refused. |
| P9-13 | New preserving verification script allocates a fresh absent PostgreSQL database; keepdb, guarded DELETE-only fixture cleanup, no cloning, and blocked destructive SQL. Tests prove non-test targets/existing databases are refused and prohibited SQL never reaches PostgreSQL. |
| P9-14 | Admin password-only login routes to the shared OTP/throttle flow; admin logout revokes the tracked session. End-to-end OTP admin login/logout regression passes. |

## Files changed

- Authentication: `accounts/challenges.py`, `throttling.py`, `security.py`,
  `views.py`, `forms.py`, `models.py`, `middleware.py`, `decorators.py`, `admin.py`,
  new accounts migration `0004_auththrottlebucket_user_otp_target_and_more.py` and
  `accounts/test_hardening.py`.
- Deployment/privacy/test infrastructure: `config/admin.py`, `apps.py`,
  `environment.py`, `logging.py`, `settings.py`, `middleware.py`, `urls.py`,
  `test_runner.py`, `test_hardening.py`, `scripts/verify_postgres.py`.
- Outbox: `notifications/models.py`, `services.py`, `admin.py`, `recovery.py`,
  `management/commands/recover_alert_delivery.py`, migration
  `0003_alert_email_claim_deliveryrecovery.py`, and `test_recovery.py`.
- Dashboard/privacy: `eligibility/dashboard.py`, `eligibility/views.py`.
- Templates: `templates/accounts/register.html`, `reset_password.html`,
  `settings.html` and `templates/foundation_home.html`; no redesign/static changes.
- Release/configuration: `scripts/package_release.py`, `.github/workflows/ci.yml`,
  `.env.example`, `requirements.txt`, `pyproject.toml`, README and CONTRIBUTING.
- Three Phase 9 documents, including [operations](django-phase9-operations.md).

## Actual verification

All Django database tests used PostgreSQL. The final complete suite used a fresh
database and the real Django 5.2.20 password hasher; no faster password hasher was
substituted. Test email was in memory, and external HTTP/provider requests were
mocked where required by the existing tests.

| Check | Actual result |
| --- | --- |
| Full Django PostgreSQL suite | **218 run, 217 passed, 1 skipped**, no failures/errors; 201.873 seconds. Includes 43 new Phase 9 tests and all 175 previous tests. |
| Platform skip | Existing `RecruitmentPDFTests.test_symlink_escape_rejected_if_supported`: Windows symlink privilege unavailable. Not removed or weakened. |
| Retained reference pytest | **42 passed** (final rerun: 14.67 seconds); original oracle/SQLModel verification retained. |
| Eligibility differential parity | **1,271 comparisons, zero mismatches**: 744 golden + 527 supplemental; 31 candidate variants and 3 golden notifications. |
| Extraction parity | `IngestionPersistenceTests.test_extraction_fields_and_original_behavior_parity` passed in the full PostgreSQL suite; enhanced extraction/fallback and multi-post regressions also passed. |
| Golden label script | 3 notifications, 9 populated expected fields, script reports 100% label completeness. This is not a claim of live extraction accuracy. |
| Django system check | Passed, zero issues. |
| Migration drift | `makemigrations --check --dry-run`: no changes detected. |
| Migrations | Both additive migrations tested on fresh databases, then applied to Django PostgreSQL. Duplicate-subject preflight passed; counts of all seven domain models stayed unchanged (all zero in this local application database). `migrate --check` passed. |
| Production deploy check | Synthetic production environment: `check --deploy --fail-level WARNING` passed, zero issues. No SMTP connection or live deployment was performed. |
| Ruff | Maintained Django code, release/integrity/verification scripts and retained contract tests passed. |
| HTTP smoke | **35 real HTTP checks passed** through a running local WSGI server on port 8019 with isolated PostgreSQL fixtures; server stopped afterward. See scope below. |
| Protected evidence | **100/100 SHA-256 checks matched**, no private artifacts unavailable; original PDF membership unchanged. |

Initial runs were not all successful: the unprivileged run hit Windows temporary
directory permission failures, a stalled run was stopped for diagnosis, and an
intermediate run exposed an admin decorator error. A targeted regression exposed
a test-mock restoration error. These were corrected, then the entire suite was
rerun successfully as above. No tests/assertions were weakened to obtain that result.

The initial 35-test focused run passed; it was not substituted for the final full
suite. Verification databases remain intentionally retained:

| Database suffix after `govmatch_verify_` | Purpose |
| --- | --- |
| `c169637f764c4ec38ec29e2748b8ae44` | Initial unprivileged run with temporary-file failures |
| `7f2ea4b2add74b97845fb10699d18db7` | Initial 35-test focused passing run |
| `b72501243ec241ceb6089bc233fd6f7e` | Interrupted diagnostic run |
| `7b71689d11a84ffaa36416525e224b1e` | Intermediate full run, admin decorator error |
| `4a6d4630f7064d02b3fc48d98f234fb3` | Focused deployment run and subsequent synthetic HTTP fixtures |
| `acd1f4fc93dd4de99a8ceff79299a1c3` | Earlier 217-test passing run and CI command smoke |
| `e4c93f2ffdac427b8e9ce8ba8fc192f0` | Final 218-test passing run after registration recovery-email preservation |

The HTTP smoke covered public list/detail/PDF, account login/logout, private cache
headers, profiles/settings/export, explicit evaluation, applied tracking/history,
alert read/unread/dismiss, foreign result/application/alert denials, candidate admin
denial, missing-CSRF rejection, POST-only logout, anonymous dashboard redirect,
admin index/review/model and recovery audit navigation. It was programmatic HTTP
verification, not a visual/mobile browser review or live provider integration.

## CI and release

CI now uses the preserving PostgreSQL runner, checks migration consistency,
retains parity/reference/extraction checks, and adds a synthetic production deploy
check. Local CI-equivalent commands passed, including reminder/match commands on
the empty isolated test database: examined/created/evaluated all zero, no delivery
requested. The recovery inspection also completed without mail.

The source ZIP was built and inspected successfully: **232 members**, including
Django applications/migrations/runtime assets, all three Phase 9 documents and
retained verification tools. Private evidence, secrets, logs and caches were
excluded. An initial sandboxed staging attempt failed on Windows temporary-file
permissions and preserved the prior ZIP; the build passed with the required
temporary-file access. The extracted ZIP then booted Django, ASGI and WSGI with
FastAPI/Starlette/app/SQLModel/SQLAlchemy/Alembic/scheduler imports blocked; system
checks and four public HTTP test-client requests passed. This verifies the source
release layout, not an unsupported standalone wheel deployment.

Remote Actions
cannot be triggered: `git remote -v` is empty. No remote CI success is claimed.
Private SQLite/PDF evidence is deliberately not shipped to CI.

## Preservation and remaining risks

All 100 protected artifacts remain byte-for-byte unchanged, including `govmatch.db`,
original `data/pdfs/`, golden data, eligibility/reference snapshots, password hash
oracle, Alembic history and prior phase reports. No database was dropped,
truncated or overwritten; verification fixture deletion was restricted to fresh
test databases. No real email, live OAuth/government crawl or schedule was run.

Deployment still requires real HTTPS/proxy/cookie/OAuth callback verification,
authorized real SMTP delivery testing, production backup/restore rehearsal,
restricted service/database/file permissions, monitoring and a supported runtime.
PostgreSQL client backup tools were not available on PATH; no backup/restore
rehearsal was run or claimed. Guidance is provided without installing tools
or creating infrastructure. Remote Linux CI, including the real symlink test,
remains unverified. HSTS subdomain/preload settings require domain-wide operator
validation; the synthetic deploy-check values do not authorize enabling them.

SMTP/PostgreSQL cannot guarantee exactly-once external delivery. Ambiguous delivery
must be reviewed; no automatic retry/reset was introduced. Legacy classification
filters still scan candidate-owned history to preserve their heuristic semantics;
match generation remains proportional to profiles × current posts. No new cache,
queue or scheduler was added. Verification databases and ignored local artifacts
are deliberately retained; there is no database cleanup authorization.

## Phase 10 and Git

Phase 9's local regression/security evidence supports **reviewing a controlled,
isolated Phase 10 migration plan after explicit approval**. It does not establish
production readiness or authorize importing legacy data. Phase 10 must define
backup/restore proof, reconciliation, dry-run targets, duplicate identity handling
and a rollback procedure before any real import.

Work remains on `django-migration`; the final delivery records the resulting
commit hash and clean working-tree check. `main` remains
`52947557caac1256128984199064bfc3b371b9e9`, matching the protected manifest.
Git history is preserved. Stop for Phase 9 approval; do not begin Phase 10.
