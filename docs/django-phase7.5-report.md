# Phase 7.5 completion report

Branch: `django-migration`. Audited baseline:
`df567b38b77a078a1d6171c75dfb551ea0701ff5`. Phase 8 was not started.
The delivery message identifies this report's commit and final working-tree status.

## 1. Removed files

Removed 36 confirmed obsolete files and moved 16 unresolved files into exact-byte,
non-executable `.txt` references under `docs/legacy-reference/` (52 original paths
retired). The complete explicit inventory is in `django-phase7.5-integrity.json`.

Deleted the FastAPI entry point, router registry and retired auth/admin/profile/
notification/settings handlers, request/response schemas, original scrapers,
legacy CSS/JavaScript, retired Jinja templates and two old authentication/settings
test modules. No directory-wide recursive delete was used.

Archived the alerts/dashboard routers, ingestion runner and seed implementation;
three dashboard/applied/alerts templates; and nine mixed legacy test modules.
The archive preserves original implementation details and acceptance cases without
an importable application, old routes, scheduler or test-collection side effects.

## 2. Retained files

The original eligibility engine, SQLModel models, package initializers, timezone
helper and extraction fallback remain importable by verification consumers.
Original password hashing, database patch logic, Alembic history, PDF layout and
classifier/domain helper remain frozen migration evidence. Framework-independent
form validators and email utilities remain unchanged; ten useful cases copied
from mixed suites now run in `tests/test_reference_contracts.py`.

The original database, PDFs, golden labels, parity tools, eligibility rules,
historical documentation and all Django implementation files remain unchanged.

## 3. Dependencies

Removed FastAPI, aiosqlite, Jinja2, python-multipart and APScheduler from project
runtime declarations. Starlette is no longer a runtime dependency through FastAPI.
Moved SQLModel to verification-only requirements/extra, Alembic to an optional
historical-migration extra and Uvicorn to an optional ASGI extra. No packages were
uninstalled from the user's shared Python installation.

Django, PostgreSQL driver, WhiteNoise, dotenv, httpx, selectolax, PyMuPDF and
Pydantic remain runtime dependencies. `requirements.txt` needed no changes;
project metadata now matches it. Pytest and Ruff are explicit verification tools.

## 4. Configuration and documentation

Updated `pyproject.toml`, `requirements-test.txt`, CI, release packaging, README,
contributing instructions and environment examples. Removed old session/cookie/
Anthropic example variables; the private `.env` was untouched. CI provisions
PostgreSQL and runs Django checks/migrations/tests, parity/reference tests,
integrity verification, Ruff and source-ZIP inspection.

The supported deployment artifact is the inspected source ZIP, with all Django
applications, migrations, templates/static assets and verification references.
Standalone wheel deployment is not claimed. Uvicorn deployment remains available
through `config.asgi:application`; WSGI uses `config.wsgi:application`.

## 5. Later-phase behavior

`django-phase7.5-handoff.md` documents dashboard classifications/filters/rechecks,
saved/applied/ignored status transitions, application reference/notes/timestamps,
per-user alert listing/dismissal, discovery/corrigendum alerts, deadline reminders,
sample seeding and outstanding mixed security/HTTP acceptance cases. It also
records old ownership/dedup/timezone pitfalls that must not be copied blindly.
This phase preserved those references and did not implement those features.

## 6. Django validation

PostgreSQL suite: **124 tests in 97.344 seconds; 123 passed, one skipped**.
The unchanged PDF symlink-escape test skipped because Windows symlink privileges
were unavailable. There were no failures/errors. This is not an all-tests-passed,
zero-skip regression claim. Archived FastAPI suites were not executed and are not
counted as passing or equivalent to the Django suite.

System check: no issues. Migration drift check: no changes. PostgreSQL migrate:
no migrations pending. Ruff passed over maintained Django code and the new
packaging, integrity and cleanup/reference test files.

## 7. Parity and retained tests

Eligibility differential verification: 744 golden-derived plus 527 supplemental
comparisons, **1,271 total, zero mismatches**. Golden labels remained unchanged.
The original golden script ran; its nine populated-label fields are not an
independent extraction-accuracy benchmark.

Standalone ingestion extraction parity test: **one passed in 0.101 seconds**.
Final retained pytest run: **42 passed in 9.59 seconds, no skips**. This includes
both unchanged original engine suites, ten recovered independent contracts,
runtime dependency isolation and release safety tests. A Windows metadata
encoding failure encountered during development was fixed with explicit UTF-8
reading and the affected suite rerun successfully.

## 8. Packaging, CI-equivalent checks and runtime independence

The release ZIP was built/inspected and exercised from an extracted temporary
copy: Django system/migration checks, original-vs-Django parity and retained tests
passed. Credentials, SQLite databases, original/private PDFs, logs, caches and
retired executable web modules were excluded; the golden dataset was included.

Isolation tests explicitly block imports of `app`, FastAPI, Starlette, SQLModel,
SQLAlchemy, Alembic and APScheduler while initializing Django, ASGI/WSGI,
ingestion services and extractor. Home, PostgreSQL health and public notification
listing requests succeed in that process. No live source requests were needed.

CI-equivalent commands ran locally on Windows/Python 3.13.5 with PostgreSQL.
The updated GitHub Actions job targets Ubuntu/Python 3.12/PostgreSQL 16; no remote
Actions execution is claimed. No automatic production schedule was configured.

## 9. Protected artifact integrity

All **100 protected/archived artifacts** verified: 84 protected files plus 16
archived originals. Includes the database, all 31 original PDF files, golden data,
schema/password/oracle evidence, verification tools and historical reports/docs.
PDF directory membership was also checked. No private artifacts were unavailable
in local strict verification. Portable text hashes accommodate Git line endings;
local strict verification checks original file bytes.

- SQLite SHA-256: `dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40`
- Golden SHA-256: `e0dc7dfa8a6b859a336e94c6d963507b0ddda6a4329424bea859219b19f27a2e`

No legacy table creation, migration, seeding or SQLite data import was performed.
The `main` reference remained equal to the recorded baseline reference. Git history
was not rewritten.

## 10. Remaining FastAPI references

The byte-preserved `app/security.py` still contains its original FastAPI imports;
it is password-format evidence, not a supported runtime module. Archived text and
historical reports/ADRs/project documents retain legacy terminology and commands.
The reference oracle and tests retain SQLModel imports. Runtime isolation tests
name blocked frameworks explicitly. These references are intentional; no FastAPI
web entry point, router registry or web-process scheduler remains active.

## 11. Remaining limitations

Unmigrated behavior remains documented reference material pending its own phase.
Private data migration is still pending Phase 10. The Windows symlink test remains
unverified on this host. Remote CI and production deployment were not executed.
Historical architecture instructions are preserved as evidence; README and the
current operations/handoff documents identify the active Django workflow.
