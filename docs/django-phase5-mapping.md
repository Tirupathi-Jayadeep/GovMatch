# Phase 5 recruitment mapping (inspection before implementation)

Baseline: `cff4722`, branch `django-migration`. Inspected the FastAPI notification
and admin routers; Source/Notification/Post SQLModels; notification/add/admin/review
Jinja templates; ingestion classifier, PDF handling, runner and scraper contracts;
audit traceability, security audit and ADR-0001; Django foundation/settings,
Phase 3 models/migrations/tests and Phase 4 authentication, sessions and templates.
The only existing `app/services` module is email delivery, not recruitment CRUD.

| Existing functionality / meaning | Django Phase 5 implementation |
| --- | --- |
| Public `/notifications/`, ordered by deadline; associated posts and source names | Paginated public listing with joined sources, prefetched posts, stable sorting and source fallback |
| Existing `/notifications/json` public read API | Paginated JSON using the same validated search, filters and ordering; explicit public fields only |
| Title/post-name search, source/status/deadline filtering requested for this phase | GET filter form with validated parameters, date range and availability; existing template has no working search/filter controls |
| Notification detail link in admin template currently has no implementation | Public notification and individual post details with all recorded vacancy/criteria fields |
| `new`, `reviewed`, `corrigendum`, `cancelled`, `error` publication statuses | Preserve stored choices; derive expired from deadline before IST today, closed from cancelled, unavailable from error, and unknown deadline explicitly |
| Nullable source | Preserve SET_NULL; show “Source unavailable” after source deletion |
| Official URL, optional application URL | Validate HTTP(S) and official domain policy from classifier (government/nic domains and IBPS); suppress unsafe legacy links on public output |
| Local PDF path (50 MiB cap and PDF magic checks in ingestion) | Dedicated Django-only PDF root, private paths, validated admin upload and ID-based safe PDF response; never serve arbitrary paths or fetch URLs |
| Admin-only notification add with initial post | Django Admin notification form with Post inline; source and post CRUD with model permissions plus active, verified, staff admin role |
| Admin notification table | Django Admin list, search, source/status/date filters and relationship links |
| Review queue: needs_review OR confidence=low; approve sets high/false | GovMatch-styled, paginated review queue with CSRF-protected approval, per-model permissions, model validation and admin audit log; edit links to Django Admin |
| Extraction provenance: confidence, source clause/page, criteria hash, ingested_by, last_verified | Preserve meanings; provenance/system fields read-only in admin; source evidence visible during review |
| Unknown criteria must not acquire invented defaults (ADR-0001 / audit D1) | Render missing values as “Not specified”; preserve zero and nullable data; validate numeric ranges and date ordering |
| FastAPI computes eligibility on creation/approval | Explicitly deferred by Phase 5 boundary: no eligibility calls, verdicts, recheck controls, dashboards or alerts |
| Scrapers, scheduler, PDF downloader and SQLite | Inspected only; unchanged and never invoked or migrated |

Completed Django phases provide PostgreSQL-only settings, domain models,
SET_NULL/cascade relationships and authentication/session enforcement. Phase 5
uses those directly and retains the existing shared GovMatch CSS and navigation.
Administrative access additionally requires Django model permissions; role alone
does not grant write access.
