# GovMatch

GovMatch uses Django and PostgreSQL to manage recruitment notifications, candidate
profiles and evidence-based eligibility checks. Django is the only active web
application. Missing or unverified criteria must never produce an eligible verdict.
See the [backend cleanup audit](docs/fastapi-cleanup-audit.md) for the runtime boundary,
protected evidence and reproducible checks.
The [product vision](docs/product-vision.md) describes personalized discovery,
daily monitoring of official sources and post-application preparation resources.

The completed migration reconciles 289 active imported records and 246 private
archive records. All 64 recruitment notifications remain pending human review.
See the [final post-migration audit](docs/django-phase11-final-audit.md),
[deployment checklist](docs/django-phase11-deployment-checklist.md),
[manual acceptance procedures](docs/django-phase11-manual-verification.md) and
[64-notification review](docs/django-phase11-recruitment-review.md). Deployment,
real provider verification and publication were not executed by that audit.

## Development

See the [candidate workflow and validation record](docs/architecture/candidate-delivery.md)
for profile discovery at `/dashboard/discover/`, preparation resource review, source
coverage checks, the version 2 comparison baseline and outstanding rollout work.

Use Python 3.12+ and a running PostgreSQL instance. From the repository/source ZIP:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-test.txt
Copy-Item .env.example .env
```

Configure `DJANGO_SECRET_KEY`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`,
`DB_PORT` and appropriate `ALLOWED_HOSTS` in `.env`. Never commit `.env`. Configure
a role with CREATE DATABASE privilege for verification; never use production credentials.
The verification script allocates and retains a fresh database per invocation;
it ignores DB_TEST_NAME and never drops or truncates a database.

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --noinput
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Public recruitment starts at `/notifications/`; Django Admin is `/admin/`.
Notification/post review uses `/admin/review/`. Ingestion runs only when explicitly invoked:

```powershell
python manage.py run_ingestion --source SSC_BOARD --dry-run
python manage.py operations_status
```

Verified candidates use `/dashboard/`, `/dashboard/saved/`, `/dashboard/applied/`
and `/alerts/`. Tracking keeps the existing Pending/Saved/Applied/Ignored states
and preserves the first application date across transitions. Dashboard GETs use
stored results; rechecks require POST. After publication, process matches and
deadline reminders explicitly:

```powershell
python manage.py process_alerts
python manage.py process_reminders
python manage.py process_reminders --user-id 123
```

Add `--send-email` only when delivery is intended; without it, commands only queue
mail and create in-app alerts. [Candidate alert operations](docs/django-phase8-operations.md)
documents preferences, IST date windows, outbox recovery, SMTP timeout and external
Windows scheduling. No automatic schedule is configured.

Read the [core coverage matrix and operator guide](docs/core-recruitment-coverage.md)
before monitoring. Core mode covers UPSC, SSC, Railway, Banking and APPSC.
The older [ingestion guide](docs/django-ingestion-operations.md) describes extended
mode. Installation does not register a task. Check Task Scheduler and the actual
source reports separately. Dry runs contact public sites. Routine tests use mocked HTTP.

## Verification and CI

```powershell
python scripts/verify_postgres.py
python scripts/evaluate_eligibility_parity.py
python scripts/evaluate_golden_set.py
python scripts/verify_legacy_integrity.py
python -m pytest tests/ -v
python -m ruff check manage.py config/ accounts/ recruitment/ eligibility/ notifications/ scripts/package_release.py scripts/verify_legacy_integrity.py tests/test_cleanup.py tests/test_reference_contracts.py
python scripts/package_release.py
python scripts/package_release.py --inspect dist/govmatch_release.zip
python scripts/verify_legacy_integrity.py --require-private
```

The Django suite uses PostgreSQL and DELETE-only fixture cleanup in its newly
allocated database. Do not use the default Django test runner under the Phase 9
no-drop/no-truncate policy. Independent reference tests use temporary
in-memory databases and never open `govmatch.db`. Report any skips explicitly.
The golden-set script reports label completeness; it does not itself run an
extractor or establish extraction accuracy. Differential tests perform the actual
original-versus-Django comparisons.

CI provisions PostgreSQL and runs the application suite, retained reference tests,
parity tools, lint and release inspection. CI checks tracked reference integrity;
private SQLite/PDF evidence is deliberately not shipped to CI. The last command
above requires the original private artifacts and is for local migration auditing.

## Dependencies and deployment

`requirements.txt` contains Django runtime dependencies only. `requirements-test.txt`
adds SQLModel for reference verification, pytest and Ruff. `pyproject.toml` mirrors
runtime dependencies and provides optional `verification`, `asgi` and
`legacy-migration` extras. SQLModel is not required by Django runtime. Historical
Alembic commands must not run against the protected database.

The supported release artifact is the inspected **source ZIP**, containing Django
applications, migrations, templates, static assets, verification references and
the golden dataset. Extract it, install requirements and configure `.env`; run
`migrate` against the designated PostgreSQL database and `collectstatic` as part
of deployment. Private databases/PDFs, credentials, logs and caches are excluded.
The ZIP is not a wheel installation layout. Optional editable installs are for
source-checkout development. Package discovery excludes the historical `app` tree.
Run differential verification from the source root with `requirements-test.txt`.
The source ZIP retains the oracle, SQLModel definitions and migration evidence.

For ASGI deployment, optionally install the server and target Django:

```powershell
python -m pip install "uvicorn[standard]>=0.30.0"
uvicorn config.asgi:application --host 127.0.0.1 --port 8000
```

WSGI deployments use `config.wsgi:application`. Configure production secrets,
allowed hosts, HTTPS/reverse proxy and static serving according to the deployment
platform; do not use the development server in production.

## Historical evidence and remaining work

`app/` contains frozen oracle/schema/password/PDF references, not a runnable web
application. Do not execute legacy database creation, migration, download or seed
functions. Preserve `govmatch.db`, `data/pdfs/`, `data/golden_set.json` and Git history.

[Phase 7.5 handoff](docs/django-phase7.5-handoff.md) records unmigrated dashboard,
applied-job and alert behavior, archived mixed tests, retained utilities and
Phase 10 migration requirements. Original architecture documents, phase reports,
ADRs and audit records are preserved as historical evidence; their FastAPI launch
and database instructions do not describe the active application. Phase 8 adds
candidate tracking, alerts and dashboard integration; see its
[mapping](docs/django-phase8-mapping.md) and [operations guide](docs/django-phase8-operations.md).

Phase 9 hardening and deployment requirements are documented in the
[operations guide](docs/django-phase9-operations.md), which supersedes earlier
email-recovery and production settings instructions. Use Django 5.2.20 or a later
5.2 security patch; install updated requirements before running migrations.
