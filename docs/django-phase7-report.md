# Phase 7 completion report

Implemented on `django-migration` on 14 December 2026. Phase 8 has not started.
The commit containing this report is identified by `git log -1` after checkout;
the final delivery message records its full hash and working-tree status.

## Architecture and sources

The inspection and migration map is in `django-phase7-mapping.md`. Django's
`recruitment/ingestion/` separates HTTP policy, source discovery, classification,
PDF processing, deterministic extraction, transactional persistence and run
orchestration. SSC, RRB, IBPS and TNPSC retain the original source-specific
selectors and discovery behavior. Runtime ingestion does not import FastAPI or
SQLModel, start a scheduler, or call the eligibility engine.

## PDFs and extraction

Downloads use bounded HTTPS requests. Validated original PDF bytes are preserved
under random private filenames. Existing PyMuPDF validation rejects malformed,
encrypted and active-content documents. Extraction reads at most 25 pages and
two million text characters. The migrated regex/Pydantic extractor works offline
without an LLM key. Predicted confidence and supporting clauses are retained;
every ingested post requires human verification. Missing text yields an explicit
low-confidence placeholder rather than fabricated recruitment criteria.

## Duplicates, updates and review

Content hashes, stable ingestion identities, URL checks and duplicate title/content
checks make repeated runs idempotent. Identical role-heading aliases are collapsed
only when all extracted criteria match. Transactions protect snapshots and posts;
failed persistence removes newly created files. Changed documents at an existing
URL create pending snapshots linked through `supersedes`, preserving old records
and PDFs. Administrators can link different-URL corrigenda explicitly.

Pending/rejected records are private. Administrators correct and verify all posts,
then approve or reject a notification through Admin Review or its Django Admin
change page. Publication retires earlier linked/current versions and marks saved
evaluations stale without changing eligibility rules or historical results.
IngestionRun provides read-only status/count/error history; Source exposes enabled
state and last-run metadata. Existing GovMatch templates and styling are retained.

## Command and scheduling

```powershell
python manage.py run_ingestion
python manage.py run_ingestion --source SSC
python manage.py run_ingestion --source TNPSC --dry-run
```

Enabled sources are controlled through environment configuration and Source admin.
Runs produce JSON counts, sanitized logs and per-source statuses; one source's
failure does not prevent others running. Failed/partial/blocked runs exit nonzero.
A PostgreSQL advisory lock prevents overlapping command runs. Dry-run performs
discovery and validation without writing database rows, PDFs or log files.

`django-ingestion-operations.md` documents environment variables, manual execution,
log locations, monitoring/recovery and Windows Task Scheduler configuration.
No scheduled task or automatic production schedule was configured.

## Security

Official-domain allowlists, HTTPS/TLS verification, public DNS checks on every
request/redirect, redirect limits, robots enforcement, crawl delays, bounded
retries/timeouts/request counts and streaming size limits protect fetching.
CAPTCHA and authentication barriers are not bypassed. Filenames cannot select
filesystem paths; PDFs remain outside public static/media roots. Logs use safe
error codes. Staff/admin permissions, CSRF protection and model validation guard
review and publication; unverified posts cannot be evaluated or published.

## Database migration

Applied recruitment migration
`0002_notification_content_hash_notification_ingestion_key_and_more`: Source
ingestion controls/status, Notification review/snapshot/hash fields and the
IngestionRun model. There is no SQLite data migration. The original FastAPI
application, original SQLite database and eligibility evaluator were unchanged.

## Automated verification

Final complete Django suite against PostgreSQL: **124 tests in 119.914 seconds,
OK, one skipped**. The skip requires Windows symlink creation privileges.
The suite includes 32 mocked ingestion tests and the existing 1,271 eligibility
parity comparisons. A separate targeted ingestion run passed all 32 tests in
21.133 seconds before the final admin-template accessibility addition; the final
complete run also covers that addition.

Coverage includes all four source parsers, HTTP/robots/retry policies, PDF safety
and text limits, classifier/extractor parity, persistence, idempotency, changed
documents and explicit corrigendum lineage, rollback cleanup, dry-run, source
isolation, overlap locking, privacy, permissions, CSRF, editing and publication.
Routine tests use mocked HTTP exclusively.

Required verification also passed: `manage.py check`,
`makemigrations --check --dry-run`, `migrate`, and Ruff over `manage.py`, `config/`,
`accounts/`, `recruitment/`, `eligibility/` and `notifications/`.

## Manual verification

Used the running Django server and actual ingestion management command with an
injected mocked HTTP transport. Each source created one pending notification and
one post. Repeated SSC ingestion produced a duplicate without extra rows; TNPSC
dry-run wrote nothing. Browser checks confirmed anonymous review protection,
private pending listings, administrator preview, premature-publication rejection,
post verification, successful publication, rejection privacy, source controls,
read-only run history, public notification details and PDF/application links.
Temporary mock records, administrator and private PDFs were removed, the browser
was signed out and the development server was stopped.

**No live government-source verification was performed.** These checks establish
application integration with fixtures, not current compatibility with live sites.

## Remaining limitations

Discovery remains anchor-based; source layout changes require selector updates.
IBPS retains its 15-cycle limit and 2020–2030 date parser. Extraction retains the
original regex/global fallbacks, has no OCR and cannot infer absent deadlines.
Standalone different-URL corrigenda need an administrator to select their parent.
A hard process/power loss can leave a run marked running or an orphan private PDF;
the operations guide explains recovery. Live source compatibility and an approved
production scheduling cadence remain operational follow-up work.
