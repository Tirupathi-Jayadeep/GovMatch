# Django recruitment ingestion operations

Install `requirements.txt` into the interpreter used by the task. For the full
regression suite also install `requirements-test.txt`. The old FastAPI process,
SQLite database and APScheduler are not used by this command.

## Manual execution

Run from the project directory with the configured Django interpreter:

```powershell
python manage.py run_ingestion --dry-run
python manage.py run_ingestion --source SSC --dry-run
python manage.py run_ingestion --source IBPS
python manage.py run_ingestion
```

Sources are `SSC`, `RRB`, `IBPS`, `TNPSC` and `APCRDA`. Source arguments are case-insensitive.
All-source execution uses the environment allowlist and each Source's `enabled`
checkbox. Single-source execution also respects both controls. Supported source
URLs are fixed in the scraper registry; arbitrary admin URLs are not fetched.

To opt in to APCRDA contract discovery, include `APCRDA` in
`INGESTION_ENABLED_SOURCES` and run `python manage.py run_ingestion --source APCRDA --dry-run`.
Omit `--dry-run` to stage validated records for human review. The current parser covers
the digital technology and legal contract layouts in [the December trial](architecture/candidate-delivery.md).
An unexpected layout or a conflicting document number, date range or prior version
requires review of the official evidence. Check `python manage.py operations_status`
for the effective inventory and latest run, including rows excluded by the listing parser.

Dry-run contacts those sources and validates/parses documents, but writes no
Source/Notification/Post/IngestionRun rows, timestamps, PDF files or log file. It
still requires PostgreSQL for duplicate checks and the overlap-prevention lock.
Actual runs emit per-source JSON statistics, write `logs/ingestion.log` and create
read-only IngestionRun history under Django Admin. Failure/partial/robots-blocked
sources yield a nonzero command exit after other enabled sources are attempted.

## Environment

`.env` is loaded by `manage.py`; do not pass secrets on a command line. Required:
`DJANGO_SECRET_KEY`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`; optional DB host/port and
standard environment settings follow the existing Django configuration.

| Setting | Default / behavior |
| --- | --- |
| `INGESTION_ENABLED_SOURCES` | `SSC,RRB,IBPS,TNPSC`; empty disables every source |
| `INGESTION_TIMEOUT` | 25 seconds; bounded 1–60, connection timeout 10 seconds |
| `INGESTION_RETRIES` | 2 additional attempts; bounded 0–5 |
| `INGESTION_CRAWL_DELAY` | 1 second between requests to the same host; robots delay/rate can require more |
| `INGESTION_MAX_ITEMS` | 100 discovered items per source; bounded 1–500 |

The migrated extractor is offline and deterministic. No LLM credential/provider
is required or called; the legacy `ANTHROPIC_API_KEY` setting is not used by
Django ingestion. Missing API keys do not prevent extraction. PDFs remain in the
private `data/django-recruitment-pdfs/` root; no static/media mapping is created.
The Django task identity needs read access to configuration and write access to
PostgreSQL, that private PDF directory, logs and its temporary directory.

## Local Windows monitoring

The local development installation uses `scripts/register_daily_ingestion.ps1` with
the absolute path to the project environment's pythonw.exe supplied via
`-PythonWindowless`. It refuses to replace an existing task. The signed-in user task
starts at 21:00 IST and runs `scripts/daily_ingestion.py`. It only operates
against local development settings. See the [execution record](architecture/candidate-delivery.md).

The task requests a wake, allows a late start after a missed trigger and runs
on AC or battery. Keep the user signed in. Locking the screen is fine.
Check `powercfg /query SCHEME_CURRENT SUB_SLEEP RTCWAKE` after changing power
plans. Both AC and DC should show `0x00000001` for full wake timer support.
This plan setting affects other wake timers and can increase battery use.
Modern Standby, firmware and network availability can delay a run. A powered-off
laptop cannot monitor at 21:00. Check the actual start and [archived receipt](core-scheduled-verification.md#how-to-check-a-run)
after resume before starting a recovery.

District codes are AP_CHITTOOR, AP_KAKINADA, AP_ANNAMAYYA, AP_TIRUPATI, AP_KURNOOL,
AP_PALNADU and AP_KRISHNA. The local allowlist includes these seven and APCRDA.
After ingestion the script independently calls [monitor_ssc](architecture/ssc-board-watch.md).
The SSC ingestion adapter remains disabled. The board check records observations only.
Check both `sources` and `ssc_watch` in `logs/daily-status.json` and confirm a recent
`finished_at` and a successful task exit. Failure of either pass requires investigation.

## Alternative manual configuration for other installations

No task is created automatically. After operational approval, create a task with:

- **Program/script:** the absolute path to the Python interpreter in which the
  project requirements are installed, for example
  `C:\Users\admin\Downloads\GovMatch\.venv\Scripts\python.exe`.
- **Arguments:** `manage.py run_ingestion` (or add `--source SSC`).
- **Start in:** `C:\Users\admin\Downloads\GovMatch`.
- **Trigger:** choose the approved cadence, appropriate to source policies.
- **If already running:** do not start a new instance. The command additionally
  holds a session PostgreSQL advisory lock and refuses overlapping runs.

Verify the interpreter manually first; an existing virtual environment may not
contain the Django requirements. Do not disable certificate validation, add
browser/OS security bypass flags, or store database passwords in task arguments.
No background scheduler runs in Django's web process.

## Monitoring and recovery

Check Task Scheduler's Last Run Result (zero means no failed/partial/blocked
source), `logs/ingestion.log`, Source last-check/status/error-code fields and the
IngestionRun admin list. Logs contain source codes and sanitized error codes,
not URL query strings, credentials or exception bodies. Rotate/archive the log
externally according to retention policy; the application does not delete logs.

Network/timeout/429/502/503/504 failures receive bounded retries. Retry-After is
respected when it fits the 30-second wait budget; longer/date-based instructions
produce `retry_later` rather than an early retry. Robots errors fail closed; 404
robots permits crawling. A crawl delay over the wait budget requires an operator
to review scheduling/policy, not bypass it. CAPTCHA, authentication barriers,
unsafe redirects/hosts, private DNS addresses and invalid PDFs are not bypassed.

Re-run after resolving an external failure. Completed documents skip by identity;
changed documents become pending snapshots. A hard process/power loss can leave
a run marked `running` or an unreferenced private PDF: inspect the process/logs
before retrying or manually cleaning up. PostgreSQL releases the advisory lock
when the connection closes. No approved PDF/record is overwritten by ingestion.

In Admin Review, compare evidence and correct each post, approve its criteria,
then approve/publish its notification. Rejection keeps the record private.
Notifications with a changed PDF at the same URL link to their previous snapshot.
For a standalone corrigendum with a different URL, an administrator can select
the earlier same-source record in **Supersedes** before publication. Publishing
retires previous current snapshots and marks their saved evaluations stale;
their original files, fields and results remain available as history.

Limits retained from the existing implementation: anchor-based HTML discovery,
IBPS's 15-cycle crawl cap and 2020–2030 date parser, regex/global-fallback criteria,
first 25 PDF pages, no OCR or automatic deadline inference when none is discovered.
A successful run with zero discoveries warrants a selector/site-policy review.
Routine tests use mocked HTTP only; live verification must be reported separately.
