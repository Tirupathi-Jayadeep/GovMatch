# GovMatch

GovMatch helps candidates in India find government recruitment notices, check eligibility for individual posts, and track applications and deadlines. It covers UPSC, SSC, Railways, banking recruitment, and the Andhra Pradesh Public Service Commission (APPSC).

A single notice can advertise several posts with different age limits, qualifications, and reservation rules. GovMatch compares a candidate's profile with the requirements for each post and explains which conditions need another look.

## What candidates can do

| Goal | Where to start |
| --- | --- |
| Browse published notices and open the official source | `/notifications/` |
| Search by job title, department, or degree and filter by deadline, eligibility, or tracking status | `/dashboard/discover/` |
| Compare profile-based matches and revisit previous checks | `/dashboard/` and `/eligibility/history/` |
| Save a shortlist, track applications, and find preparation resources | `/dashboard/saved/` and `/dashboard/applied/` |
| Review match alerts and deadline reminders | `/alerts/` |

Public notices are available without signing in. Personalized features require a verified account and a candidate profile.

**How to read a result** — An eligible result means the recorded requirements checked by GovMatch are satisfied. A confirmed disqualifying condition can produce a not eligible result. Missing evidence or conflicting rules may leave the result at *Needs verification*. Always check the issuing authority's notice and amendments before applying. Applications are submitted through the authority's own portal.

## How a notification becomes a match

1. **Collect.** Source-specific connectors discover official notices and download PDFs with origin, size, and content checks.
2. **Extract.** GovMatch distinguishes recruitment notices from supporting documents and drafts post-level criteria. Optional offline tools compare text, tables, and OCR results.
3. **Review.** Staff inspect source evidence and resolve incomplete requirements in `/admin/review/` before publication.
4. **Match.** The eligibility engine evaluates reviewed criteria against candidate profiles. Candidates can revisit results, recheck a post, and update its tracking status.

Coverage depends on source availability and review. Revised Railway JE allocations and 13 APPSC reservation checks still require issuer clarification. The [verification report](docs/benchmark100.md) separates first-pass results from checks repeated after tuning.

## Run locally

Use Python 3.12 or newer and a running PostgreSQL server. Create a local database and a role that can apply migrations. The following commands use PowerShell.

```powershell
git clone https://github.com/Tirupathi-Jayadeep/GovMatch.git
Set-Location GovMatch
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-test.txt
Copy-Item .env.example .env
```

Set `DJANGO_SECRET_KEY` to a unique random value in `.env`. Set `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT` for your local database. Keep the local hosts in `ALLOWED_HOSTS`. Leave SMTP unset for local console email.

```powershell
python manage.py check
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Open [GovMatch](http://127.0.0.1:8000/) or sign in to [Django Admin](http://127.0.0.1:8000/admin/). A fresh database starts empty. Private candidate records, downloaded PDFs, and database backups are excluded from the repository.

### Try source discovery

```powershell
python manage.py run_ingestion --source SSC_BOARD --dry-run
python manage.py operations_status
```

The dry run contacts the official source without publishing jobs. Installation leaves scheduling and external email delivery unconfigured. See the [source monitoring guide](docs/core-recruitment-coverage.md) and [alert operations guide](docs/architecture/candidate-alert-operations.md) before enabling either.

## Development and verification

Django 5.2 serves the application and renders the templates. PostgreSQL stores recruitment data, profiles, and decisions. PyMuPDF reads native PDF text. The historical eligibility engine and SQLModel definitions are retained for comparison tests.

| Directory | Responsibility |
| --- | --- |
| `accounts/` | Authentication and candidate profiles |
| `recruitment/` | Source connectors, extraction, review, and published posts |
| `eligibility/` | Matching rules, discovery, saved jobs, and application tracking |
| `notifications/` | Alerts, reminders, and delivery preferences |
| `templates/` and `static/` | Candidate and reviewer interfaces |
| `scripts/` and `research/notification_benchmark/` | Operational checks, evaluation tools, and document manifests |

Use a dedicated development PostgreSQL role with permission to create databases. The verification runner creates and retains a separate test database on each invocation.

```powershell
python manage.py makemigrations --check --dry-run
python scripts/verify_postgres.py
python -m pytest tests/
python scripts/evaluate_eligibility_parity.py
python scripts/verify_legacy_integrity.py
```

For offline extraction experiments, install `requirements-extraction.txt` in a separate environment alongside the test requirements. The [extraction validation guide](docs/extraction-validation.md) explains reference labels and holdout scoring. The [benchmark instructions](docs/benchmark100.md#reproduction) describe how to obtain and verify the required source PDFs.

## Deployment

For scheduled monitoring on an always-on Linux host, see the [operator guide](docs/linux-monitoring.md)
and [example user crontab](scripts/govmatch.crontab.example). The example explicitly enables real email.
Preview the staff backlog without sending mail with `python manage.py staff_digest`.

Install `requirements.txt` for the Django runtime. Configure production secrets, allowed hosts, HTTPS, and static file serving. Apply migrations and run `python manage.py collectstatic --noinput`. Serve `config.wsgi:application` or `config.asgi:application` with a production server.

Review the [deployment checklist](docs/django-phase11-deployment-checklist.md), [production settings](docs/django-phase9-operations.md), and [CI workflow](.github/workflows/ci.yml) before release.
