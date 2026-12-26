# GovMatch architecture at 3b1cc53

15 December 2026 · django-migration · documentation-only assessment

**Hold public launch.** The migrated data is reconciled. The lifetime of credentials, publication decisions and evaluation evidence after launch needs stronger controls. The [risk register](technical-risk-register.md) separates observed paths from possible consequences. [Verification](production-readiness-gap-analysis.md) and the [roadmap](improvement-roadmap.md) give acceptance criteria. No changes to application behavior are authorized.

## System boundary

One Django deployment, one PostgreSQL transaction boundary, one private PDF store. Four apps share ORM models. HTML uses Django templates and static assets. JSON is served by individual views. There is no independently deployed API, broker or scheduler in the tracked deployment. External services are Google sign-in, SMTP and official recruitment sites. Operator commands run separately.

| Boundary | Actual path and responsibility |
|---|---|
| Bootstrap | manage.py, config/asgi.py and config/wsgi.py load config/settings.py. config/environment.py validates flags and origins. config/urls.py mounts home, health, recruitment, eligibility, notifications, admin and accounts. |
| Web | Security middleware wraps custom headers, WhiteNoise, sessions, common, CSRF, auth, device session enforcement, messages and frame protection. DTL renders templates/ with static/. Production uses manifest static storage. Health checks the database. |
| Accounts | accounts/views.py coordinates forms, authentication, mail and profile/settings mutations. security.py, challenges.py, throttling.py, signals.py, hashers.py and middleware.py handle sessions, verification, abuse controls and compatibility. |
| Recruitment | recruitment/views.py handles public search, HTML/JSON, PDF access and review. admin.py includes inline post editing. validators.py checks URLs, storage containment, PDF objects and numeric bounds. ingestion/ owns discovery through publication. |
| Decisions | eligibility/evaluator.py is framework independent. services.py supplies typed inputs, local date and transaction boundaries. tracking.py performs owned status changes. dashboard.py builds projections and initiates bulk checks. |
| Communication | notifications/services.py imports evaluation services, creates alerts and claims delivery. accounts/email.py sends multipart mail. notifications/recovery.py records manual resolutions. |
| Evidence | recruitment/legacy_migration.py and legacy_import.py plus management commands support the frozen migration. scripts/ provides verification, package and restore tools. app/ retains SQLModel, old engine, extractor, schemas, hash and database history. No FastAPI entry point in the web path. See [reference boundaries](../../app/README.md). |
| Operations | requirements.txt and pyproject.toml describe runtime requirements. requirements-test.txt adds reference tooling. CI uses PostgreSQL 16 and Python 3.12. scripts/package_release.py builds the source archive. docs/, memory/, historical root reports and ADRs provide context, not runtime configuration. |

## Data and transaction map

- User owns multiple Profile and UserSession rows. Authentication uses email. Username, email and session digest have uniqueness constraints. Google subject has conditional uniqueness. The manager normalizes email, while the plain unique field alone does not enforce lowercase across other writers. Profile has a user/activity index, no unique active-profile constraint. Selection orders active first and then by primary key. Whether multiple active profiles should be allowed is a product question.
- Source → Notification → Post. Deleting a source clears the notification FK. Revision links are optional self-references. Source/deadline, URL, status, review and post review indexes support common filters. Ingestion identity is nullable and unique. Manual records do not require this identity. Date ordering, revision checks and numeric ranges rely on validation code.
- Profile × Post → one EligibilityResult by unique constraint. Status has a database check. Profile/verdict and profile/status indexes support user collections. Notes, applied timestamp, application reference, verdict, reasons, clause, checks JSON, hashes and freshness timestamps share one row. There is no separate immutable list of decisions. Removing the profile or post cascades to this row through Django.
- Alert requires an owner. Optional notice and post links cascade on deletion. The event key is unique when present. User/dismissed/creation and delivery-state indexes serve distinct workloads. DeliveryRecovery retains a nullable link after alert deletion. IngestionRun captures per-source operations. LegacyImportRun and LegacyImportRecord provide a protected run reference and source identity ledger, not a continuously updated copy of active rows.
- Migration files span accounts 0001–0004 and the other three apps 0001–0003. The current ledger authenticates the import checkpoint. Legitimate changes such as an upgraded password will cause the strict Phase 11 snapshot comparison to fail. Investigate drift before changing evidence.

## Traced operations

### Authentication and access

Login consumes IP and account attempts in PostgreSQL using keyed buckets and row locks. Database errors deny attempts. Django authenticates, then verification or optional email 2FA runs before login. Challenges share one user slot, bind purpose and target, expire after ten minutes and retain the live attempt budget. Middleware checks the device digest, expiry and active flag and refreshes activity after 60 seconds. Reset revokes sessions. Admin delegates login to this flow and checks active staff, verified state and role. Recruitment additionally checks model permissions. A legacy admin role alone does not confer access.

Google callback consumes session state, validates verified email, checks subject binding, clears an unverified local credential when linking and respects 2FA. Local repeat registration lacks an equivalent ownership safeguard. Sensitive settings have uneven proof requirements. See R1–R2.

### Recruitment read and write paths

Listing and JSON share listing_context. Approved current notices are joined to source and posts prefetched, then filtered by date, status, availability, source or title/post substring with distinct and stable pagination of 20. Detail and PDF permit approved historical notices and privileged previews. Application links are suppressed for unavailable states. Approved PDFs are accessible anonymously by design. Content is read up to the limit plus one byte and parsed before streaming, with private cache policy.

run_ingestion takes a PostgreSQL session advisory lock. SSC, RRB, IBPS and TNPSC adapters feed ScrapedItem records. SafeHTTPClient checks allowed HTTPS hosts, public addresses, redirects, robots, delay, response bounds and retries. A fresh client per PDF resets client-local counters. The runner caps items, filters document classes, skips repeated URLs and isolates errors per item/source. Disabled sources do no discovery. A dry run can still contact official sites.

PyMuPDF extracts text from at most 25 pages with a text budget. The fallback detects headings, searches 20 lines per title and substitutes document-level values. Gender, experience and other shared assumptions deserve manual comparison. Confidence reflects matches, not calibrated accuracy. prepare_item forces review and supplies a placeholder if necessary. persist_item checks duplicate keys or same-source title/content, locks source and writes snapshot and posts atomically, attempting file cleanup on exception. Filesystem changes cannot participate in PostgreSQL rollback.

approve_post validates, raises confidence and clears the flag. publish_notification locks source, posts and notice, checks all posts, retires older same-source URLs or ancestors and invalidates earlier fingerprints. Review logging for the notification occurs after that service transaction. Manual admin writes follow another path. The default, review coverage and revision inference matter as much as the public read filter (R3–R5).

### Evaluation and tracking

A verified user selects an owned profile. evaluate_for_user locks profile, post, then notice and rechecks publication. The evaluator checks age including cutoff and relaxation, gender, education ladder, branch, percentage, state and experience. A failed criterion dominates ambiguity, otherwise uncertainty yields check. Cancellation or expiry overrides the verdict. Unknown deadlines and insufficient review confidence cap a positive decision. The implementation supplies reasons and clause evidence. Agreement with a historical oracle cannot establish accuracy against a new official circular.

update_or_create replaces decision fields while preserving tracking. The input fingerprint includes typed values, India-local date and a literal rule version of 1. Date changes can invalidate it before the separate three-day threshold. update_tracking locks profile then result, retaining application metadata across status changes. track_post evaluates before tracking. Dashboard filters approval and ownership. Owner-only historical result views and past alert messages intentionally have broader visibility than public search. The alert template labels withdrawn links as historical. These surfaces need distinct acceptance tests.

### Matching, delivery and failure semantics

process_alerts traverses all eligible user profiles × approved current posts. Each pair enters a transaction, locks shared rows and may call evaluation again. process_reminders narrows saved/applied rows by deadline and user windows, then checks again under locks. Alert creation uses preferences and event keys. Delivery requires explicit --send-email. The worker claims a row with skip_locked, checks current preferences and evidence, commits a UUID claim, sends outside the transaction and conditionally finalizes. Failure or ambiguity is operator-owned. Recovery requires stopped workers, matching claim, age of at least an hour and evidence. Retry requires confirmed non-acceptance. This is a useful outbox with limited delivery guarantees.

## Architectural judgment

Keep the modular monolith. Shared transactions are valuable for ownership, tracking and review. The most consequential coupling is between publication and ingestion, decision history and mutable tracking, and login state and email delivery. Put invariants at those use-case boundaries. A generic ORM repository would duplicate query composition without resolving any of them. Distributed services would introduce cross-service recovery before there is evidence of independent capacity needs. See R13–R15 for the conditions that could change this judgment.
