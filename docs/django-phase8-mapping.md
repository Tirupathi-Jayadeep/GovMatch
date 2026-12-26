# Phase 8 feature mapping (before implementation)

Baseline: `f4fa49bf1bd907ae060b48e4661f362345680902`, `django-migration`.
Inspected the preserved dashboard/alerts/runner/templates/mixed tests, current
models/views/forms/email/preferences, audits/ADRs and completed phase reports.

| Reference behavior | Django implementation |
| --- | --- |
| Unique result per profile/post; pending/saved/applied/ignored | Reuse EligibilityResult and its unique constraint; owned transactional tracking service; no extra application/bookmark model |
| First applied timestamp; reference/notes; cancel by resetting status | Preserve first timestamp and metadata across transitions; explicit editing can clear reference/notes; never delete eligibility evidence |
| Active profile fallback | Owned profile selector, active-first default; explicit invalid/foreign profile IDs rejected |
| Saved/applied lists and dashboard classifications, search, filters, sort, groups | Authenticated dashboard/applied/saved DTL pages, same GovMatch styles; SQL aggregates and joined result queries; grouping/classifications are display heuristics only |
| Dashboard GET implicitly evaluates everything | GET remains read-only; explicit POST recheck or alert-processing command calls the unchanged Django evaluator |
| Global/userless alerts and post-only dedup | Required owner and unique event hash scoped to user/post/notice version or deadline; no invented owner for existing unassigned records |
| Dismissal/history | Separate read timestamp and dismissal; owned individual/all-read and dismiss POST actions; paginated active/history views |
| Saved/applied reminders within seven days | Reusable IST service; existing 1d/3d/7d/off preference caps the seven-day window; catch-up through deadline day; one reminder per user/post/deadline |
| Missing/expired/changed deadlines | No reminder for missing/past/closed/private/superseded records; changed date has a new identity; delivery revalidates current evidence |
| Discovery triggers eligibility/alerts | Separate process_alerts command evaluates approved/current recruitment for owned profiles of active, verified users, generates eligible/check alerts and relevant update alerts; ingestion remains independent |
| Corrigendum broadcasts | Relevant users with previous evaluations/current tracked results; preserve old application/results and link to published revision; changed tracked criteria/deadline/status detected with processing version metadata |
| Stored preferences not fully enforced by old runner | Honor new-jobs, deadline, profile/attention and email preferences; never notify inactive/unverified users or orphan profiles |
| Email abstractions | Existing Django mail backend; persistent outbox state, atomic claim, sanitized failures, explicit delivery option; no new provider |
| APScheduler in web process | Explicit reminder/match commands and external Windows Task Scheduler documentation only |

## Required schema changes proposed before implementation

EligibilityResult already supports applications and saved posts. Add only
`notification_seen_hash` processing metadata and a database constraint for existing
supported result statuses. Do not change evaluator inputs, rules, criteria hashes,
golden data or original oracle.

Alert requires owner NOT NULL, read_at, unique nullable event_key (old owned alerts
can remain without a generation key), deadline_on, email state and attempt/sent
timestamps. A migration must stop with an actionable error if existing unowned
alerts require review, rather than assigning them to an arbitrary candidate or
discarding evidence. Existing manual/historical alerts default to suppressed
email, avoiding retroactive sends.

New-match Check alerts require new-jobs and profile-attention preferences. Updates
to tracked recruitment use the existing profile/attention preference; settings
help text will clarify this. Email preference only controls email, not in-app
history. Saved and applied are mutually exclusive existing states, not independent
collections. Application date is the first recorded applied timestamp, matching
the reference; resetting status preserves it.

Email is claimed before external delivery to avoid duplicate sends after uncertain
failures. Automatic retries cannot promise exactly-once SMTP delivery; failed or
interrupted claims require operator review. No automatic production schedule or
real-provider test email will be configured or sent in this phase.
