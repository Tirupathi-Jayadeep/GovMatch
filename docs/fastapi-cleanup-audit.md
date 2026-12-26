# GovMatch backend cleanup audit

23 December 2026 · Local Windows workspace · Git base `7f76b3f` with existing working changes

## Runtime and scope

Django is the sole active web backend. `manage.py`, `config/urls.py`, `config/asgi.py` and `config/wsgi.py` expose Django. Settings select PostgreSQL. The PowerShell task registrations and Python scheduling scripts invoke Django management commands. No second HTTP server, legacy scheduler, FastAPI router registration, alternate startup command, Dockerfile, Compose service or Procfile was found in project deployment inputs.

The repository scan covered tracked, untracked and ignored files. It examined import syntax in 330 Python source files, package metadata, dependencies, environment variable names, CI, scripts, docs, release archives, archived tests and local caches. Git internals and installed library sources were excluded from the application import scan. Virtual environments were checked separately by distribution inventory. The verification interpreter contained 39 installed distributions after cleanup. No FastAPI, Starlette, APScheduler, aiosqlite or python-multipart distribution was present.

## What was removed

The original source files for the web server, routers and scheduler were already retired. No Python source modules, original tests, migrations, PDFs, databases, datasets or historical records were deleted.

| Finding | Disposition |
| --- | --- |
| Ignored `govmatch.egg-info` | Removed five obsolete generated files and the empty metadata directory. `requires.txt` and `PKG-INFO` advertised the retired stack. `SOURCES.txt` named nonexistent main, seed, router, schema and test sources. `top_level.txt` named only app. `dependency_links.txt` was empty of dependencies. |
| Orphan CPython 3.13 caches under `app` | Removed 19 files with no source module. These covered main and seed, eight router caches, two schema caches, the ingestion runner and six old scraper caches. All 19 matched archived or deleted sources in the Phase 7.5 inventory. |
| Orphan pytest bytecode | Removed 12 obsolete bytecode files for alerts/apply, applied dashboard, audit gap closure, auth, ingestion, multi-profile, phases 0, 1, 3 and 4, routes and settings/auth. Eleven mapped to archived or deleted tests. The remaining multi-profile cache referenced the retired FastAPI application and legacy database, had no corresponding source or importers and was not a collected test. Active tests and archived source copies remain. |
| Django session setting | Removed the obsolete framework comparison from a comment. The eight-hour lifetime is unchanged. |

The ignored artifacts were local housekeeping. The durable changes restrict setuptools package discovery to the five Django packages and their subpackages, reject retired modules, trees and generated distribution metadata in release archives, add import and packaging regression checks, run `pip check` in CI and document the verification boundary. The old launch instructions in frozen historical files remain intact.

## Dependencies and retained references

- `requirements.txt` and the project dependencies already agreed. Django, psycopg2-binary, python-dotenv, WhiteNoise, HTTPX, selectolax, PyMuPDF and Pydantic support the current runtime. No active requirement needed deletion. The obsolete metadata additionally named FastAPI, Jinja2, aiosqlite, python-multipart, pytest-asyncio and other old dependencies. No global environment was uninstalled or changed.
- `requirements-test.txt` and the verification extra retain SQLModel, pytest and Ruff. SQLAlchemy supports SQLModel and in-memory reference contracts. Alembic remains an optional schema-inspection extra. Uvicorn is an optional Django ASGI server targeting `config.asgi:application`. Its logging controls are still applicable.
- The only Python import of FastAPI is in frozen `app/security.py`. Password migration tests read specific pure functions without importing the module. The old request handlers in this evidence are intentionally unsupported. Never start this file or install FastAPI to use Django. `app/database.py`, SQLModel models, Alembic files, `alembic.ini` and the original SQLite store support historical inspection and migration checks.
- `app/engine/eligibility.py`, model classes, `app/timezone.py`, `eligibility/parity.py` and the differential script support the original oracle. `app/ingestion/llm_extractor.py` is compared with Django extraction. The original PDF helper and classifier remain evidence. The form schemas and mock email utility are exercised by reference contracts. Source ZIPs include the evidence and tests. Installed package discovery excludes `app`.
- `tests/test_cleanup.py` deliberately blocks legacy imports during Django startup and requests. `tests/test_backend_boundary.py` guards imports, dependencies, packaging, retired paths and protected-version drift. `recruitment/test_import_preparation.py` explains password evidence isolation. `recruitment/test_contracts.py` checks the technology name in an issuer's job description. This is recruitment content.
- The README, contributor guidance, project context, app README, Phase 5–11 mappings and reports, operations and deployment notes, historical architecture and runbook, ADRs, JSON audits, memory notes, project text, original Word document, changelog, previous ZIPs and `docs/legacy-reference` preserve history or explain exclusions. Older instructions are historical. A private, ignored local environment file has an unused legacy session variable. Its value was neither printed nor changed. The public template uses Django settings.
- `scripts/integrity/phase7_5` contains four additional inert text copies for verifying historical hashes. Their purpose is explained below.

## Integrity and data

The old verifier failed before cleanup. Four already changed files were still compared against Phase 7.5 hashes. They were the ingestion operations guide, the Django evaluator, its parity adapter and the differential command. Restoring those active paths would have reverted existing work. The four original byte sequences were recovered from the existing local release ZIP, matched against the unchanged original manifest and cross-checked against Git with line-ending normalization. The verifier checks those originals and independently checks the exact pre-cleanup working versions against `scripts/integrity/working_versions.json`. Changes to any of these files still fail verification. Future intentional edits need a new reviewed working hash. The original manifest, original eligibility engine, scripts, adapter and evaluator were not edited by this cleanup.

| Check | Observed result |
| --- | --- |
| Strict and portable integrity checks | 100 original entries and four working versions passed. No private file missing locally. |
| Independent before/after inventory | 1,852 files matched byte for byte, including the research tree, all 31 original PDFs, SQLite, five prior releases, historical records, migration archives and verification assets. The local inventory in `logs/backend-audit-before.json` is excluded from releases. |
| SQLite SHA-256 | `dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40` |
| Golden set SHA-256 | `e0dc7dfa8a6b859a336e94c6d963507b0ddda6a4329424bea859219b19f27a2e` |
| PostgreSQL | Read-only repeatable-read checks of all 26 working tables matched before and after. 1,171 rows including 73 notices and 125 posts. Aggregate fingerprint `cda449c40b447d16984dd2e57310b93faa84c155fcc89afc2de4b3f27fa1371e`. No working migrations or candidate jobs were run. The test runner retains isolated verification databases. |

## Eligibility and extraction

The complete differential JSON output had the same SHA-256 before and after cleanup and in the unpacked source ZIP on this machine, `7d8d75adf3e6cda24e332ce1523d0cd3556d72c5407a10d99e133848bf5dfc45`. The platform-independent version 2 mismatch digest remained `e25fef2a8641af7068d1cb7e3a1db72d2a1613921c6d76573b3a3b8c73c982f9`.

Across 31 candidate variants, 744 golden and 527 supplemental comparisons ran. Of 1,271 cases, 1,145 already differed on at least one field. Of those, 277 had different verdicts. Django returned check for 195 original eligible cases and 82 original ineligible cases. Cleanup introduced zero new differences. The separate golden-set script counted nine populated expected fields across three notices. Its reported 100% measures label completeness only. The Django extraction parity tests exercised both extractors.

## Regression and release results

| Verification | Result |
| --- | --- |
| Complete Django suite on fresh PostgreSQL | 384 discovered, 381 passed, three skipped and zero failures in 405.522 seconds. |
| Follow-up on all three skips | The two opt-in catalogue tests passed with `GOVMATCH_SCALE=1`, including 5,000 posts. The PDF symlink escape test was skipped again because this Windows environment could not create the link. That branch remains unverified here. |
| Retained pytest suite | 54 passed, including the original engine, model and extraction contracts, in-memory reference tests, Django startup and HTTP requests with legacy imports blocked, metadata and release checks. |
| Django and dependency checks | System checks, migration consistency, `pip check`, maintained-code Ruff and Git whitespace checks passed. |
| Temporary source ZIP | Built, inspected and extracted outside the source import path. Synthetic production settings passed Django deployment checks. Both Django handlers loaded. Portable verification passed 68 original checks plus four working versions. The 32 intentionally absent private entries were SQLite and the 31 original PDFs. |

No deployment, external delivery, legacy database migration or original FastAPI process was run. This audit covers the local workspace and synthetic deployment configuration. Archived FastAPI tests remain historical documents and are excluded from the pass count.

## Follow-up verification on the current workspace

The first audit above describes the cleanup window. Subsequent district review work changed the local catalogue and added tests. Its database state is separate from the original 1,171-row snapshot. The follow-up used read-only transactions on the working database, fresh databases for Django tests and synthetic deployment settings. No migration or restoration was applied to the working database.

- The repeat scan parsed 332 project Python files. The only framework import found was `from fastapi ...` in the preserved password evidence at `app/security.py:11`. Both deployment handlers loaded with the legacy modules blocked. The historical `docs/runbook.md` still refers to Alembic and a legacy session variable. Use the [Django deployment instructions](../README.md) for current operations.
- Release inspection now takes every retired source path from the Phase 7.5 manifest, including deleted schemas and archived tests. It rejects those paths as executable files while retaining their historical text copies. The retained suite passed all 56 tests with a unique temporary directory and local database access. The initial sandbox run had temporary file and startup failures.
- The temporary 417-member source ZIP passed inspection and synthetic production checks. Collecting static assets before loading WSGI and ASGI resolved the initial missing-static-directory warning. The unpacked ZIP passed 68 original checks and four working checks. The 32 private files stayed outside the ZIP. The complete Windows UTF-8 parity output matched the original digest both locally and inside the unpacked source tree.
- Strict integrity verification passed all 100 original checks and all four working versions. The independent 1,852-file inventory matched again. Django system checks, migration checks, dependency consistency, Ruff and whitespace checks passed.
- The first 389-test run exposed missing required URLs in a district test fixture. The fixture now uses the scraper's declared URLs. All five tests in that module passed on rerun. The fixture correction did not change application code.

- The final complete run with `GOVMATCH_SCALE=1` took 518.455 seconds. Of 389 Django tests, 388 passed, one skipped and none failed. Both catalogue scale tests passed. The Windows PDF symlink test remains unverified because creating the link requires an unavailable privilege.
- Repeated read-only checks of the 26 working PostgreSQL tables produced the same aggregate fingerprint, `41233444a5103d92141c9704f47174cfbf62448be9c17e81698f04c834be4cbf`, with 1,175 rows including 73 notices and 125 posts. This follow-up fingerprint covers sorted row JSON across each table. Compare it only within this verification window.

## Reproduction

Use the source root with a local PostgreSQL verification role and the test dependencies installed. The strict integrity command requires the original private data.

```powershell
python -m pip check
python manage.py check
python manage.py migrate --check
python manage.py makemigrations --check --dry-run
$env:GOVMATCH_SCALE = "1"
python scripts/verify_postgres.py
python -m pytest tests/ -q
$env:PYTHONIOENCODING = "utf-8"
python scripts/evaluate_eligibility_parity.py
python scripts/evaluate_golden_set.py
python scripts/verify_legacy_integrity.py --require-private
```

Use a new ZIP destination when retaining older release snapshots. The default packaging CLI replaces the default release filename.
