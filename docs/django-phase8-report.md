# Phase 8 completion report

Branch: `django-migration`. Baseline:
`f4fa49bf1bd907ae060b48e4661f362345680902`. Phase 9 was not started.
The delivery message supplies the commit containing this report and its final
working-tree status. Feature mapping was recorded before implementation in
`django-phase8-mapping.md`.

## 1. Applications

Reused the existing unique EligibilityResult per profile/post and the four existing
Pending/Saved/Applied/Ignored states. Candidates can start tracking from a vacancy,
mark Applied, edit/clear application reference and notes, change status and view,
search, filter, group, sort and paginate their records. First applied timestamp is
preserved across repeated submissions, re-evaluation and all status transitions.
Returning to Pending removes a record from Saved/Applied without deleting its
eligibility evidence, original application date or metadata. Historical/closed
records remain editable; unavailable application links stay suppressed.

## 2. Saved posts

Save/unsave uses Saved/Pending on the same owned result. Repeated saves reuse the
database-unique pair. Saved and Applied are existing mutually exclusive states,
not separate independent bookmarks. Multiple owned profiles are selectable;
foreign/orphan profiles are unavailable. No unnecessary application table was added.

## 3. Alerts and reminders

`notifications/services.py` separates match/update generation, IST reminders and
email outbox delivery. Every new alert has a required user and an event hash unique
to its owner, recruitment and version/deadline. Read/unread and dismissal are
separate, with individual/all-read, individual/all-dismiss and paginated history.

`process_alerts` explicitly evaluates approved/current recruitment for profiles
owned by active, verified users; profile-selection flags do not discard interests.
It preserves application metadata, reuses fresh results and generates new eligible/
Check alerts, relevant linked revisions and tracked criteria/deadline/status/
official-portal updates. Unrelated candidates do not receive a global linked-
revision broadcast. Initial processing establishes existing-result version baselines.

`process_reminders` processes Saved/Applied records inside the selected 1/3/7-day
preference window (maximum seven days), including deadline day. Missing, expired,
cancelled, erroneous, private and superseded records are excluded. Duplicate
profiles, repeated commands and concurrent workers share one user/post/deadline
identity. A changed deadline permits a new dated reminder. Profile/post/notification
locks and transactions protect ownership and updates.

Both commands support `--user-id` and optional `--send-email`, emit JSON counts and
run without web-process schedulers. External Windows Task Scheduler examples,
monitoring, environment and recovery guidance are in `django-phase8-operations.md`.
No automatic production schedule was configured.

## 4. Dashboard

Added profile summary, SQL-derived recorded verdict/tracking counts, upcoming
deadlines, recent evaluations and recent/unread alerts. Owned profile selection,
text/agency/verdict/status/deadline filters and the preserved education/sector/
job-type/location display classifications support the dashboard and saved/applied
pages. Search includes application reference/notes. Sorting and grouped pagination
preserve filter parameters. Empty/error states and stale/historical indicators are
explicit. GETs perform no evaluation or alert creation; explicit POST recheck can
target all published recruitment or one validated public notification.

Joined queries avoid N+1 loads; tests compare query counts with small/large result
sets. Statistics describe stored evaluations, including history, rather than
silently treating stale verdicts as current eligibility.

## 5. Email

Extended the existing Django email abstraction; no new provider or credentials
were introduced. New-jobs, profile/attention, deadline and email preferences are
honored, with clarifying settings descriptions. SMTP credentials remain in
environment configuration; SMTP_TIMEOUT defaults to 15 seconds, bounded 1–60.
Without SMTP, recruitment development mail uses in-memory delivery so candidate
addresses are not dumped into command logs. Existing account email behavior is
unchanged. Tests and manual mail verification use locmem/mocks only.

Pending messages are atomically claimed with PostgreSQL SKIP LOCKED and revalidated
against ownership/preferences, publication, dismissal, current criteria/deadline
and tracking state. SMTP runs after claim commit. Sent/failed/suppressed/ambiguous
claims are not automatically sent again. Failures use sanitized logs and nonzero
command exits. Messages contain public recruitment evidence, not application notes,
registration references or authentication secrets.

## 6. Models and migrations

- `eligibility.0003_eligibilityresult_notification_seen_hash_and_more`: processing
  version metadata and a CHECK constraint for the four supported tracking states.
- `notifications.0002_owned_alert_delivery`: required owner, read timestamp, unique
  nullable event key, deadline snapshot and email state/attempt/sent timestamps.
  Existing owned history defaults to suppressed email. Unassigned existing alerts
  cause an actionable migration failure without invented ownership or deletion.

Both migrations were applied successfully. Subsequent drift/migrate checks found
no changes or pending migrations. No SQLite data migration was performed. The
original oracle, pure Django eligibility rules, golden labels, legacy references,
password/schema evidence and original PDFs remain unchanged.

## 7. Routes and templates

| Route | View / behavior |
| --- | --- |
| `/dashboard/` | `eligibility.dashboard.dashboard`, default recorded eligible view |
| `/dashboard/saved/` | Same view, Saved collection |
| `/dashboard/applied/` | Same view, Applied collection |
| `/dashboard/recheck/` | POST owned profile recheck |
| `/applications/<pk>/` | GET editor / POST owned tracking update |
| `/posts/<pk>/track/` | GET profile/status form / POST evaluate and track |
| `/alerts/` | Active/history/read/type filters and pagination |
| `/alerts/<pk>/<action>/` | POST read/unread/dismiss |
| `/alerts/all/<action>/` | POST all-read/all-dismiss |
| `/admin/notifications/alert/` | Read-only outbox/alert monitoring with view permission |

New templates: eligibility dashboard, tracking table/editor, action error and
notifications alerts. Updated shared navigation/messages, overview links, vacancy
and evaluation tracking links and settings descriptions. `static/candidate.css`
adds responsive cards, filters and forms using the existing GovMatch design.
README, CI and source-release required-file inspection include Phase 8 workflows.

## 8. Security and integrity

Authentication, active/verified ownership checks and POST/CSRF guard candidate
changes. Identifiers are validated through scoped querysets/forms. Administrators
cannot bypass candidate ownership through these routes. Alert admin is read-only
and requires explicit model view permission. Database uniqueness, NOT NULL and
status constraints complement transactional services. Form lengths, escaped HTML
and existing official/application-link validation protect rendering and delivery.
No new file serving, external provider or frontend framework was introduced.

## 9. Automated verification

Final complete PostgreSQL Django suite: **175 tests in 134.036 seconds; 174 passed,
one skipped, no failures/errors**. This includes 51 new Phase 8 tests. The unchanged
PDF symlink-escape test skipped because this Windows host lacks symlink privileges;
this is not a zero-skip regression claim. Concurrency cases cover simultaneous
application creation, tracking versus recheck, reminders and email delivery claims.
Worker test connections close explicitly and final test-database teardown succeeds.

Retained verification suite: **42 passed in 13.35 seconds, no skips**. The retained
packaging tests were rerun with Windows Temp-directory access after sandbox fixture
setup errors; no tests were weakened or removed. Eligibility differential tool:
**1,271 comparisons, zero mismatches**. Phase 7 extraction parity remains covered
by the complete Django suite.

Required system check, migration drift check, migrate and Ruff passed. Both new
commands also passed no-work smoke execution after fixture cleanup without sending email. CI was
updated to include those command checks. The 214-file source ZIP builds and passes release
inspection, including required Phase 8 services, commands, templates and static
assets. An extracted copy passed Django system/migration checks and all 42 retained
tests in 13.73 seconds. Remote GitHub Actions was not run.

Strict SHA-256 verification passed for **all 100 protected/archived artifacts**,
including the original database, 31 original PDFs, golden labels, oracle/rules,
parity tools and preserved reference snapshots. SQLite SHA-256 remains
`dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40`.
`main` still matches the preserved baseline reference.

## 10. Manual verification

Through the running local Django server and disposable accounts, verified empty
dashboard, navigation, vacancy-to-save flow, Applied state, reference/notes editing,
reference search/recently-applied sorting, reset to Pending, return to Saved and
preservation of the original application timestamp/reference. A foreign candidate's
disposable application returned 404. Alerts appeared for the correct user; read,
unread, all-read, dismissal and history worked.

Actual scoped reminder commands produced created=1/sent=1, then created=0/sent=0;
locmem recorded exactly one mail. Scoped match commands produced one new match,
then zero duplicates without re-evaluation. Unscoped smoke commands after fixture
cleanup produced zero work. Mobile 390px viewport inspection showed responsive
cards and no page overflow (DOM width 375px, scroll width 375px); viewport override
was reset. The browser was signed out, disposable users/profiles/results/alerts/
recruitment were removed and the development server was stopped. No real-provider
email or live government request was made.

## 11. Remaining limitations

Email attempts are at-most-once, not guaranteed exactly-once external delivery.
Failed/interrupted claims require operator/provider review before any deliberate
retry. In-memory development delivery is not real mailbox delivery. Match processing
is proportional to profiles × current posts; very large histories materialize
display-filter rows before pagination. Classifications retain legacy heuristics
and never replace eligibility rules. Production scheduling, real SMTP delivery and
remote GitHub Actions execution were not performed. The Windows symlink-security
test remains limited by host privileges. Phase 10 data reconciliation is still
pending; no protected legacy evidence was removed.

## 12. Git

Changes are limited to Phase 8 on `django-migration`; the delivery message records
the commit and observed clean-tree status. `main` and Git history were preserved.
Stop for approval before Phase 9.
