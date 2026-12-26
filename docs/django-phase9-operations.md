# Phase 9 operations

This guide supersedes earlier production-setting and email-recovery instructions.
Django and PostgreSQL are the active application. No scheduler is installed or
enabled by application startup. The original SQLite database, PDFs, reference
oracle and frozen evidence are not runtime storage and must not be migrated by
these procedures. Phase 10 requires separate approval.

## Deployment prerequisites

Install the updated requirements in an isolated Python 3.12+ environment. Django
must be 5.2.20 or a newer 5.2 security patch. Runtime requirements remain separate
from SQLModel/pytest verification extras. Do not run frozen Alembic/create-table
code. Apply the two additive Phase 9 migrations to the designated Django
PostgreSQL database only, after backup and staging verification:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py migrate --noinput
python manage.py migrate --check
python manage.py collectstatic --noinput
python manage.py check --deploy
```

Account migration checks for duplicate nonempty Google subjects and stops without
choosing an owner or rewriting an identity. Investigate any duplicates before
continuing. Migrations add the throttle table, bound OTP destination, unique Google
subject constraint, delivery claim UUID and recovery audit table. Existing live
email-change codes without a persisted destination must be reissued after rollout.
Stop old web/delivery workers before deploying; do not mix old and new outbox code.

| Setting | Production requirement |
| --- | --- |
| `ENVIRONMENT` | `production`; other values are development/testing only |
| `DJANGO_DEBUG` | `false`; production refuses `true` or malformed booleans |
| `DJANGO_SECRET_KEY` | Random, private, at least 50 characters; no example/default keys |
| `ALLOWED_HOSTS` | Explicit public hostnames, no wildcard; configure proxy host validation too |
| `CSRF_TRUSTED_ORIGINS` | Optional comma-separated HTTPS origins, no paths, credentials or wildcard |
| `DJANGO_TRUST_PROXY_HEADERS` | Default false; opt in only when the trusted proxy strips client-supplied forwarded headers and overwrites the scheme header |
| `DJANGO_HSTS_SECONDS` | Defaults to 3600 in production; increase only after HTTPS validation |
| `DJANGO_HSTS_INCLUDE_SUBDOMAINS`, `DJANGO_HSTS_PRELOAD` | Default false; enable only after every affected hostname supports permanent HTTPS |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Dedicated Django PostgreSQL database and restricted runtime role; secrets stay outside Git/artifacts |
| `DB_SSLMODE`, `DB_SSLROOTCERT` | Production defaults to `require`; remote plaintext modes rejected; use `verify-full` with a trusted root for server identity validation |
| `RECRUITMENT_PDF_ROOT` | Absolute private path outside static/public trees, separately protected and backed up |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | Authorized provider and sender; production refuses console fallback |
| `SMTP_USE_TLS`, `SMTP_USE_SSL` | Exactly one true in production; 587/TLS or 465/SSL as provider requires |
| `SMTP_TIMEOUT` | Bounded to 1–60 seconds, default 15 |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional OAuth; exact HTTPS callback `/auth/callback`, configured with provider |

HTTPS redirection, secure session/CSRF cookies, private/no-store account responses,
auth no-referrer policy and security headers are enforced. CSP retains existing
inline styles for the current GovMatch templates. Production static storage uses
WhiteNoise compressed manifest files; collect static files before starting workers.
Never publish a directory containing private PDFs, `.env`, database backups or
logs through the reverse proxy. The custom PDF view remains the access boundary.

Bind WSGI/ASGI workers to loopback or a private interface behind a hardened HTTPS
proxy. If optional Uvicorn is selected, target `config.asgi:application` and disable
raw access logging (`--no-access-log`); set its forwarded-header trust list to the
actual proxy addresses. Do not trust arbitrary internet forwarding headers.
WSGI uses `config.wsgi:application`; Django runserver is development only.
Configure proxy logs to omit query strings, authorization, cookies and request
bodies. Reset/OAuth query tokens must never enter access logs. Application
production logs retain controlled event/error-type/status information without
exception values or request URLs. Restrict log access and retention.

Production `/health/` returns only `{"status":"ok"}` or a 503 unavailable result.
Monitor status and latency without exposing database version/credentials. Secure
the monitoring network; liveness probes must not generate mail or evaluation.
Admin requires active, verified, staff, admin-role users plus model permissions.
Admin login uses the same throttled OTP-aware flow as candidate login. Ordinary
reviewers can review recruitment but cannot mutate account security or grant
privileges; superusers manage accounts.

## PostgreSQL verification without destructive cleanup

```powershell
python scripts/verify_postgres.py
python scripts/verify_postgres.py accounts.test_hardening
python scripts/evaluate_eligibility_parity.py
python scripts/evaluate_golden_set.py
python -m pytest tests/ -v
python scripts/verify_legacy_integrity.py --require-private
```

Use a nonproduction verification role with CREATE DATABASE. The script verifies
that a randomly named `govmatch_verify_<uuid>` database does not exist, creates it,
then runs Django tests with keepdb, no parallel database cloning and DELETE-only
fixture cleanup confined to that name. DROP DATABASE and TRUNCATE are blocked by
the test SQL guard. All databases are deliberately retained, even after failure.
Do not use ordinary `manage.py test`, which drops/truncates fixtures by default.
No cleanup of retained databases is authorized in this phase. Test email is
forced to the in-memory backend. Mocked provider tests do not verify live SMTP,
OAuth, government services or production TLS.

Auth throttles use HMAC keys in PostgreSQL so separate workers share atomic
attempt reservations. A database failure denies authentication reservations.
Expired entries stop limiting automatically; operators may periodically delete
only expired throttle rows through an explicit, reviewed maintenance operation.
No automatic cleanup job or schedule is created here.

## Email claim inspection and recovery

Generation and delivery are explicit separate operations. `process_alerts` and
`process_reminders` without `--send-email` create only in-app alerts/outbox entries.
IST date windows, unique event keys and locked records preserve idempotency.
Preference checks run again immediately before claiming delivery.

Delivery commits a unique UUID and `sending` state before calling SMTP; completion
updates only that same UUID. A crash before SMTP leaves a stuck claim; a crash
after provider acceptance is ambiguous. Failed and sending records are NEVER
automatically retried. This avoids silently duplicating possibly accepted mail.
SMTP is not transactional with PostgreSQL, so exactly-once external delivery is
not claimed. A changed claim produces an error event and requires review.

Read-only inspection, safe to run without mail permission:

```powershell
python manage.py recover_alert_delivery
```

Output contains alert ID, state, claim UUID (or `none` for a pre-Phase-9 claim) and
attempt time, not recipient/message/SMTP credentials. It lists sending/failed
attempts at least one hour old. Use the read-only admin outbox for recent failures.

For a resolution, stop ALL delivery workers and scheduler invocations. Wait for
active SMTP calls/processes to finish; killing a client does not prove a server
did not accept mail. Inspect provider logs and record a nonsecret ticket/reference
as evidence. Do not put addresses, passwords or tokens into evidence/CLI history.
Replace placeholders below only after operator review:

```powershell
python manage.py recover_alert_delivery --alert ID --claim CLAIM --action suppress --operator OPERATOR --evidence TICKET --workers-stopped
python manage.py recover_alert_delivery --alert ID --claim CLAIM --action sent --operator OPERATOR --evidence TICKET --workers-stopped
python manage.py recover_alert_delivery --alert ID --claim CLAIM --action retry --operator OPERATOR --evidence TICKET --workers-stopped --not-delivered
```

`sent` records provider-confirmed acceptance, `suppress` prevents delivery when
uncertain/unwanted, and `retry` requeues only with explicit confirmation of NO
provider acceptance. If that cannot be established, suppress rather than retry.
Claim/state/age checks and audit insertion are one locked transaction; stale or
competing resolutions fail. Commands send no email. A subsequent separately
authorized delivery run rechecks user preferences/current recruitment. Recovery
evidence survives account deletion with an empty alert link. Admin cannot edit or
delete recovery records. Restrict shell/database access to trusted operators.

## Backups, restore and rollback

Before deployment, take an access-controlled PostgreSQL custom-format `pg_dump`
using a service credential/passfile outside Git; never log its connection secret.
Snapshot private Django PDFs together with a manifest of relative paths, sizes
and SHA-256 hashes. Keep source ZIP/checksum, schema migration state and application
version with the backup. Encrypt backups, restrict access and test retention.
The protected SQLite/PDF oracle evidence remains unchanged and separate.

Rehearse restoration into a NEW, explicitly named, previously absent PostgreSQL
database and a NEW private file directory. Create the database only after checking
it does not exist; use `pg_restore --no-owner --no-privileges` WITHOUT `--clean`,
drop/truncate or overwrite options. Compare row counts, constraints, migration
state and file hashes before pointing an isolated test process at it. Do not run
reminders, ingestion or email while verifying restored data. A successful synthetic
restore is not evidence that real production backups or credentials work.

For rollback, stop workers and preserve the current database/files first. Choose
a compatible code version or restore to a new target and change the connection
only after validation. Do not reverse migrations by dropping evidence or overwrite
an existing database. Phase 9 schema changes are additive; mixed old/new workers
are unsupported. Never run legacy migrations against `govmatch.db`.

## Windows scheduling review

No Task Scheduler task is created or enabled. A future authorized task should use
the dedicated virtualenv Python executable, absolute manage.py path, correct
working directory and service account secret access. Use Asia/Kolkata/IST timing,
disallow overlapping runs, capture safe exit status/logs, and distinguish alert
generation from deliberate `--send-email` delivery. Monitor failed/stuck claims;
never schedule automatic failed/sending-to-pending resets. Preserve the earlier
Phase 8 IST/preference instructions subject to the stricter recovery procedure here.

Live SMTP/OAuth/TLS, production backup restoration and remote CI require separate
operational evidence. Passing local mocks and deploy checks alone does not certify
production readiness.
