# Phase 11 ordered deployment checklist

Decision: **Deployment-ready with manual prerequisites**. This is an operator
plan, not deployment authorization. No deployment, certificate installation,
real email, provider-setting change, user reset or publication ran in Phase 11.
Use the [manual procedures](django-phase11-manual-verification.md) for acceptance.

1. **Environment preparation — manual operator.** Choose the approved host/domain,
   service account and maintenance window. Use a new Python 3.12+ virtualenv
   without system-site-packages; install `requirements.txt` and the explicitly
   selected ASGI server extra. Record/pin the reviewed installed versions and run
   `python -m pip check`. The local verification environment inherits unrelated
   Selenium/typing-extensions packages and does not pass this extra environment
   check; do not copy that environment into production. Source ZIP is the supported
   artifact, not a standalone wheel. Do not run the FastAPI history under `app/`.
2. **Production secrets — manual operator.** Inject secrets outside Git/process
   arguments: `DJANGO_SECRET_KEY` (random, private, at least 50 characters), DB and
   mail credentials, optional Google credentials. Set `ENVIRONMENT=production`,
   `DJANGO_DEBUG=false`, explicit `ALLOWED_HOSTS`, and HTTPS-only
   `CSRF_TRUSTED_ORIGINS` where cross-origin posting is intended. Use `.env.example`
   only as a field reference. Do not print real secrets or authentication query
   tokens in diagnostics. See [Django's checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).
3. **PostgreSQL — manual DBA.** Select the migrated database, or restore a verified
   populated snapshot into a new production target. An empty database plus schema
   migration does not contain the 289 migrated records. Never rerun the Phase 10
   importer. Separate schema-owner/migration and runtime roles; runtime must be
   NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION and NOBYPASSRLS, with only
   needed table DML/sequence/schema access. Do not change the local test role:
   it deliberately has CREATEDB for isolated tests/restore. Provision passwords
   interactively/through a secret manager, never in report SQL/history. Grant
   default privileges from the migration owner as needed; verify the runtime role
   cannot ALTER/DROP tables or access unrelated databases. Remote production DB:
   prefer `DB_SSLMODE=verify-full` and a trusted `DB_SSLROOTCERT`; verify the actual
   TLS session and private network/firewall. Do not claim local loopback `prefer`
   tests verify remote encryption or server identity.
4. **Backup — manual operator.** Before any production change, create a private
   custom `pg_dump --format=custom --no-owner --no-acl --file=NEW_FILE`, supplying
   connection credentials privately. Snapshot private active PDFs to a new private
   directory with a relative-path SHA-256 manifest. Preserve originals, archives,
   existing backups and current populated target. Record application version,
   migration state and checksums. Encrypt/offsite-copy per the deployment policy.
5. **Migration consistency — operator after target confirmation.** Run
   `python manage.py check`, `python manage.py makemigrations --check --dry-run`,
   `python manage.py migrate --plan`, `python manage.py migrate --check`.
   Phase 11 adds no migrations. If a restored target unexpectedly has pending
   migrations, stop and review before any explicitly approved `migrate --noinput`.
   Never reset, drop, truncate, fake migrations or execute historical Alembic.
6. **Static collection — operator build step.** Set an appropriate static root;
   run `python manage.py collectstatic --noinput`. Verify the WhiteNoise compressed
   manifest and hashed CSS/JS assets. Phase 11 collected 533 files successfully
   under synthetic production settings in an isolated build directory. Keep
   private PDF, backup, archive and log roots separate from all public/static roots.
7. **Application server — manual operator.** Use `config.asgi:application` with the
   selected Uvicorn server; WSGI alternative is `config.wsgi:application` with a
   supported WSGI host. Never production runserver/reload. Bind only loopback/private
   interfaces, with a host/service process supervisor and controlled worker count.
   Example ASGI arguments: `--host 127.0.0.1 --port 8000 --no-access-log
   --proxy-headers --forwarded-allow-ips=127.0.0.1` when that is the actual trusted
   proxy address. No new infrastructure framework is required. Do not expose the
   worker port directly to the internet.
8. **Reverse proxy/HTTPS — manual infrastructure administrator.** Install a valid
   certificate/chain for the real hostname and configure renewal monitoring. Reject
   unknown hosts. Strip incoming forwarded headers and overwrite Host, forwarded
   scheme and client IP from the trusted connection. Enable
   `DJANGO_TRUST_PROXY_HEADERS=true` only after proving that boundary. With ASGI,
   Uvicorn's trusted proxy handling must populate the real client IP; verify two
   distinct client IPs remain distinct for authentication throttling. A WSGI proxy
   setup requires the same explicit client-IP validation. Use HTTPS redirection,
   secure cookies and HSTS; increase HSTS/include-subdomains/preload only after all
   affected hostnames are verified. Current synthetic HSTS tests are not live TLS.
9. **Private PDFs — manual operator.** Set `RECRUITMENT_PDF_ROOT` to an absolute
   private directory and copy only verified active PDFs with manifest equality.
   Grant the service account read access there; deny it archive/backup/original
   SQLite access. Do not add a proxy alias, MEDIA/static mapping or directory
   listing for private files. Use the Django PDF view: pending records require an
   authorized reviewer; only approved public documents can be publicly downloaded.
10. **SMTP and OAuth — manual integration administrator.** Configure the provider
    host/port, sender and exactly one of TLS/SSL as required (normally 587 with
    STARTTLS or 465 with SSL). Confirm sender authorization/SPF/DKIM/DMARC with the
    mail operator. Configure Google HTTPS callback exactly `/auth/callback` on the
    selected origin, plus consent/test users as applicable. Do not send mail or
    alter provider settings under this audit; obtain explicit authorization for
    the limited real tests in the manual report.
11. **Administrator — manual authorized owner.** Verify a dedicated active,
    verified, staff, admin-role account and required model permissions. The migrated
    historical admin label alone is intentionally insufficient. Do not promote a
    migrated user or reset a real password implicitly. If separately approved,
    `python manage.py createsuperuser` creates a new dedicated operator account
    interactively; grant ordinary reviewers only necessary recruitment permissions.
12. **Health — manual acceptance.** Run `python manage.py check --deploy` under
    the actual production environment and test `/health/` through HTTPS. It must
    return only `{"status":"ok"}` (or unavailable 503), not DB/version details.
    Monitor latency, error rate, DB connectivity, storage space and process restarts.
13. **Login/logout — manual owner, controlled account first.** Verify real browser
    CSRF, session rotation, OTP if enabled, logout/revocation, expiry and private
    profile ownership. No real-account login ran here; see the encoding-upgrade
    consent caveat in the manual report. Do not put credentials/cookies in tickets.
14. **Recruitment — manual authorized reviewer.** Review all 64 entries in the
    [review report](django-phase11-recruitment-review.md), using official circulars
    and amendments. Resolve missing/expired dates, duplicates, criteria and parent
    links with documented evidence. Leave every record pending until that review
    and explicit approval; no bulk automatic publication. Verify pending notices
    are absent from list/search/API/dashboard. Approval of deployment is not
    approval of recruitment records.
15. **PDF access — manual staging/acceptance.** Verify a separately approved public
    sample downloads through Django, pending/rejected/archived records return 404
    to candidates, and traversal/unsafe uploaded PDFs are rejected. No private
    source paths may appear in responses. Do not change the 64 pending records
    just to run this test; use controlled staging fixtures.
16. **Eligibility — manual controlled staging.** Evaluate a new controlled profile
    against a reviewed fixture, compare the stated evidence and stale-result UI.
    Do not recheck/recalculate the 107 imported historical evaluations. Parity and
    extraction regressions already pass; real interactive staging acceptance is
    a separate activity.
17. **Alerts/reminders — manual staging, explicit sending approval.** Exercise
    preferences, owner isolation, idempotent event keys, failure/stuck-claim handling
    with in-memory mail or a provider sandbox. `process_alerts`/`process_reminders`
    without `--send-email` still write outbox records; do not run against the live
    target during acceptance without authorization. Do not schedule sending or
    automatic retries. Failed/sending claims need provider evidence and the
    [Phase 9 recovery procedure](django-phase9-operations.md).
18. **Recovery — manual infrastructure operator.** Repeat the verified local
    pattern on production backup storage: absent new isolated DB, new private PDF
    root, `pg_restore --no-owner --no-acl --exit-on-error --single-transaction`,
    no clean/drop/create/overwrite flags. Verify counts, UTC-normalized fingerprints,
    FK constraints, PDF hashes and isolated Django connectivity. Provision runtime
    grants separately; dumps are not a backup of cluster roles/global grants.
    Do not point users, SMTP or schedulers at the rehearsal. Local actual-data
    restoration passed; remote disaster recovery, RPO/RTO and retention remain
    operator acceptance. See [PostgreSQL restore options](https://www.postgresql.org/docs/17/app-pgrestore.html).
19. **Logs/monitoring — manual operator.** Production private formatting is enabled.
    Configure proxy logs to record path without query strings (`$uri`, not
    `$request_uri`), authorization, cookies or bodies. Protect/rotate logs; monitor
    DB, disk, certificate expiry, 5xx, throttling and failed/stuck outbox claims.
    Do not print OTPs/reset links/OAuth codes or hashes. No scheduler is installed
    by application startup; any schedule needs separate operator authorization.
20. **Rollback — manual explicit approval.** Stop relevant workers, preserve the
    current populated DB/PDFs and evidence, then select a compatible application
    version or restore the chosen backup into a new target and validate it before
    switching connections. Preserve post-deployment user changes. Never restore
    over live, reverse/drop evidence tables, wipe the import ledger, rerun import,
    change eligibility rules or revive SQLite/FastAPI. Do not restart delivery
    workers across incompatible versions or retry ambiguous SMTP acceptance.

The new audit utilities are operator tools, not web/scheduled tasks:
`scripts/audit_postmigration.py` verifies the frozen Phase 10 snapshot read-only;
`scripts/verify_restore.py` creates private backups and a new retained restore DB.
Their current Phase 10 fingerprint pin deliberately rejects later changed live
data; review a new expected snapshot instead of bypassing it.
