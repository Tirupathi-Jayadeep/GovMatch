# Candidate alerts and reminder operations

Run with the same interpreter, environment and PostgreSQL configuration as Django.
The database role needs normal application writes, not superuser permissions.

```powershell
python manage.py process_alerts
python manage.py process_reminders
python manage.py process_reminders --user-id 123
python manage.py process_alerts --send-email
python manage.py process_reminders --send-email
```

Without `--send-email`, commands create in-app alerts and queue email; no mail is
sent. The flag also drains the existing pending outbox, up to 500 records per run.
`--user-id` scopes both processing and email delivery to that owner and rejects
unknown identifiers. Each command emits JSON counts. Delivery failures produce a
nonzero exit after recording failed state; successful records are not resent.

`process_alerts` evaluates current approved recruitment for owned profiles of
active, verified users, reusing fresh evaluations and the unchanged evaluator.
Inactive profile-selection flags do not discard existing profile interests.
It preserves application state and first application timestamps. It produces
new eligible/check alerts, relevant linked revisions and tracked criteria/deadline/
status updates. New Check alerts require new-jobs and profile-attention preference.
Revision alerts are associated with users who have evaluations of their ancestry;
unrelated candidates do not receive a global revision broadcast. Initial processing
establishes version baselines for previously stored results.

Run this after administrative publication and periodically for changes. Ingestion
itself does not evaluate candidates or email unverified extraction. Dashboard GETs
never generate eligibility results, alerts or reminders. Candidate POST recheck
refreshes results; the next alert command processes their notification events.

`process_reminders` covers Saved/Applied results with deadlines today through seven
days ahead in Asia/Kolkata. Existing preferences select a 1-, 3- or 7-day window;
Off suppresses reminders. It catches up inside the window rather than requiring an
exact scheduled day. Missing, expired, cancelled, erroneous, superseded or private
notifications are excluded. One user/post/deadline identity covers multiple
profiles and repeated runs. A changed deadline permits one new dated reminder.

All generated alerts have owners and unique event identities. Read/dismissed state
is not reset by processing. Email is revalidated against preferences, publication,
current criteria/deadline, tracking state and dismissal before claiming delivery.
In-app history remains a record of what was known at creation time, even after
dates, criteria or publication change. It is not a statement of current eligibility.

## Mail and failure monitoring

Existing `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and
`SMTP_FROM_EMAIL` configure Django mail. `SMTP_TIMEOUT` defaults to 15 seconds
(bounded 1–60). Credentials belong in environment configuration, never task
arguments. Without SMTP, recruitment alerts use Django's in-memory backend rather
than printing candidate addresses to the development console. Existing account
verification email behavior is unchanged. Tests use locmem/mocked mail and need no
external service. Recruitment messages contain
public recruitment evidence, not application references, notes, passwords or OTPs.
Sent state describes delivery through the configured backend; an in-memory
development delivery does not mean a real mailbox received the message.

Django Admin's Alerts list is read-only monitoring for administrators with
`notifications.view_alert`. It shows owner/type/read/dismissal/delivery state and
attempt/sent timestamps. Candidates manage only their own alerts through the UI.
Commands print counts, not candidate identities or credentials. Mail failure logs
contain safe labels/classes, not exception bodies or SMTP tokens.

Workers atomically claim Pending email using PostgreSQL row locks and SKIP LOCKED.
The claim commits before calling SMTP. This prevents concurrent or repeated sends
but cannot guarantee exactly-once external delivery after a process/network crash.
Failed and Sending claims are deliberately not automatically retried. Inspect
provider records and attempt timestamps before any explicit operator recovery;
reset to Pending only after establishing that a duplicate send will not occur.
Do not bulk reset states blindly. Pending backlog is processed in later runs.

Each profile/post update is transactional; interruptions preserve completed work.
Match processing is proportional to candidate profiles × published posts and uses
per-record locks. Schedule large installations conservatively; no worker queue or
new notification provider is introduced. Dashboard display classifications retain
legacy heuristics and materialize the selected profile's filtered rows before
pagination; joined queries avoid N+1 loads, but very large histories may need later
SQL classification/index optimization.

## Windows Task Scheduler (documentation only)

No task was created. After approval, configure separate tasks:

- Program: the absolute configured Python interpreter.
- Arguments: `manage.py process_alerts --send-email` or
  `manage.py process_reminders --send-email`.
- Start in: `C:\Users\admin\Downloads\GovMatch`.
- Trigger: an approved cadence (for example daily reminders at 08:00 India time);
  ensure the machine's trigger timezone/cadence is correct. Computation uses IST
  regardless of the host timezone.
- If already running: do not start a new instance. Database identities and email
  claims additionally protect concurrent runs; no scheduler starts in Django.
- Monitor Last Run Result, captured JSON output and read-only Alert email state.

Use local manual commands first. Do not configure production scheduling or send
test email to real candidates as part of setup verification.

## Migration preflight

`notifications.0002_owned_alert_delivery` refuses to proceed if unassigned alerts
exist. Review ownership explicitly; it does not invent recipients or delete rows.
Owned historical alerts start with suppressed email to prevent retroactive sends.
`eligibility.0003` adds only alert-processing metadata and a constraint for the
four existing tracking states. Phase 10 must map any unsupported legacy status
or orphan ownership explicitly before importing data. No SQLite data is read by
these migrations and the original database/documents remain protected.
