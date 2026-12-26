# Phase 7 inspection and implementation map

Baseline `e5d9b7a`, branch `django-migration`. Inspected all four scrapers and base,
PDF/classifier/offline extractor/runner, Source/Notification/Post, admin/review,
audit D1–D9 and completed Django phases including eligibility integration.

| Original | Django integration |
| --- | --- |
| SSC/RRB/TNPSC anchor parsing | Preserve source-specific parsers and endpoints; use a shared restricted HTTP client |
| IBPS category → cycle → PDF crawl, 15-cycle cap, date/title strategies | Preserve navigation and parsing with per-request robots checks, bounded responses and safe redirects |
| Fail-open unbounded urllib robots lookup | Fail closed on unavailable robots; explicit 404 permits access; enforce restrictions on every requested path/redirect |
| PDF TLS/magic/50 MiB, first 25 pages | Preserve originals in private Django storage; reuse stronger Phase 5 PDF validation; extract with PyMuPDF, without OCR |
| Classifier excludes results/admit cards | Preserve exact classifier regexes |
| `llm_extractor.py` | Copy deterministic regex/Pydantic parser into Django package, preserving extraction logic; no paid provider/API key required |
| Labelled title aliases emitted twice | Persistence removes leading “Post Name:”/“Designation:” labels and deduplicates only identical resulting criteria; the copied extractor remains unchanged |
| SQLite ORM and commits inside runner | Replace with separate PostgreSQL persistence service, per-item atomic transactions and source/run history |
| Deduplicate URL OR title then skip forever | Content/metadata identities and database uniqueness; repeated documents skip; changed documents become linked snapshots, never overwrite approved records |
| Corrigenda generate alerts and verdicts | Preserve separate corrigendum records; require review/publication. Alerts and automatic candidate recomputation are outside this phase |
| Low confidence OR needs_review queue | Force all new ingested posts through review, including predicted-high confidence; add notification approval/rejection and publication gate |
| Scheduler imported/started in FastAPI | Standalone `run_ingestion` management command; external Windows Task Scheduler documentation only |

Dependencies: httpx, selectolax, PyMuPDF and Pydantic; no LLM provider or scheduler.
Existing extractor limits remain: heuristic/global fallback criteria, no OCR, no
guaranteed deadline extraction (only existing discovered dates), limited live HTML
coverage and IBPS date parser's existing 2020–2030 bound. Do not invent criteria
or fabricate source text when no PDF is available.

Security changes are deliberate: HTTPS only, redirects revalidated, official
domains/public DNS only, timeouts, bounded retries/size/crawl delay, no CAPTCHA or
authentication bypass and sanitized error codes. TNPSC's existing official
application hostname `apply.tnpscexams.in` is explicitly allowed as a link; broad
commercial-domain suffix matching is not added.

Manual/previously approved records keep their public behavior. New ingested
records are pending; approved revisions retire prior current snapshots without
deleting their evidence/results. Public endpoints and evaluation policy exclude
pending/rejected records. The eligibility rule module is unchanged.

Dry runs may contact enabled official sources but do not persist database rows,
PDFs or run records. Overlapping commands are blocked by a PostgreSQL advisory
lock. No source is contacted by web-process startup, tests or migrations.
