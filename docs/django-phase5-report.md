# Django Phase 5 — Recruitment management

Implemented on `django-migration`, 14 December 2026. The inspection and
before-change mapping are in [django-phase5-mapping.md](django-phase5-mapping.md).

## Features and routes

| URL | View / behavior |
| --- | --- |
| `/notifications/` | `notification_list`: public notification cards and vacancy tables; search titles/post names, source and publication-status filters, availability, inclusive deadline range, stable sorting and 20-record pagination |
| `/notifications/<id>/` | `notification_detail`: source, publication status, application availability, dates, official/application links, PDF actions and associated posts |
| `/posts/<id>/` | `post_detail`: recorded vacancy, salary, age, qualification, degree/branch, marks, experience, restrictions and source evidence |
| `/notifications/<id>/pdf/` | `notification_pdf`: verified private PDF download; `?view=1` enables native browser viewing |
| `/notifications/json` | `notification_json`: same filters/order/pagination, explicit public fields; envelope contains `results`, `count`, `page`, `pages` (the original FastAPI API remains unchanged) |
| `/notifications/add` | Permission-checked redirect to the Django Admin notification creation form |
| `/admin/review/` | `review_queue`: paginated posts with `needs_review=True OR confidence=low`, source evidence and editing/approval controls |
| `/admin/review/<id>/approve/` | `approve_post`: POST-only, validate post and parent notification, mark high confidence, clear review flag, record Django audit entry atomically |
| `/admin/recruitment/source/` | Source CRUD, source search, robots filter, related-notification navigation |
| `/admin/recruitment/notification/` | Notification CRUD, source/status/ingestion/deadline filters, publication date hierarchy, title/post/source search, post inline editing, PDF upload and related-post navigation |
| `/admin/recruitment/post/` | Post CRUD, post/title/qualification search, source/confidence/review filters and notification autocomplete/navigation |

Stored statuses remain `new`, `reviewed`, `corrigendum`, `cancelled`, `error`.
Availability is derived: cancelled = Closed; error = Unavailable; deadline before
IST today = Expired; today remains Open. Unknown deadlines remain explicitly
unknown. Closed/expired/error records remain readable with application links
suppressed. Missing values are not replaced by invented criteria; zero survives.
Deleted sources use the existing SET_NULL behavior and a visible fallback.

## Templates and static assets

Created `templates/recruitment/{list,detail,post,review,notification_summary,
posts_table,pagination}.html`, `templates/admin/base_site.html`,
`static/recruitment.css` and `static/admin_govmatch.css`.
Updated `templates/base.html` and `templates/foundation_home.html` for working
recruitment/review/admin navigation and a recruitment entry point.
The existing GovMatch CSS, sidebar and responsive layout are retained. Django
Admin keeps its built-in controls with GovMatch branding, colors and review links.
No frontend framework was added.

## Security and correctness

- Public recruitment routes accept GET only. Writes use Django Admin or the
  POST-only review action; CSRF protection remains enabled.
- Recruitment management requires an active, verified, staff account with the
  administrator role **and** the relevant Django model permissions. Candidates
  remain blocked even if accidentally granted staff/model permissions.
- Official URLs preserve the original government/NIC and IBPS domain policy;
  credentials, unsafe schemes, spoofed domains and unusual ports are rejected.
  Invalid legacy URLs are not rendered as public links or emitted in JSON.
- Numeric ranges, age ordering, finite marks, positive source page numbers,
  publication/deadline ordering and foreign keys are validated through models and
  admin forms. Review approval also calls full model validation.
- PDFs use a separate private `data/django-recruitment-pdfs/` directory, never a
  static/media mapping or the FastAPI PDF directory. Upload names become UUIDs.
  Downloads use notification IDs and generic filenames; storage paths and raw
  extraction text are absent from public HTML/JSON.
- Uploading and serving both check the 50 MiB limit, PDF signature, parseability,
  page count, encryption and parsed active-content/attachment objects. Traversal,
  absolute paths and resolved paths outside the PDF root are rejected. Responses
  use PDF MIME, nosniff, restrictive CSP and private/no-store caching. No remote
  PDF fetching or scraping occurs.
- Ingestion metadata, extraction text, verification timestamps, source check
  timestamps and criteria hashes are read-only in Admin; direct PDF path editing
  is excluded. Approval changes only the post review fields, matching the old flow.
- Joined sources, prefetched posts and joined inline/admin relationships avoid
  per-record queries. Distinct post counts stay accurate during admin search.

## Verification

Commands run with the configured PostgreSQL backend, not SQLite:

| Command | Result |
| --- | --- |
| `python manage.py check` | No issues, zero silenced |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `python manage.py migrate` | No migrations to apply |
| `python manage.py test --noinput` | 64 tests in 88.857 seconds: 63 passed, 1 Windows symlink-privilege skip; zero failures/errors |
| `python -m ruff check manage.py config/ accounts/ recruitment/ eligibility/ notifications/` | All checks passed |

35 new Phase 5 tests cover public access, empty/missing data, detail fields,
search deduplication, combined/invalid filters, sorting, pagination, IST expiry,
closed/error/unknown status handling, source deletion, unsafe URL suppression,
HTML escaping, JSON fields, method restrictions, URL/numeric/date validation,
PDF bytes/headers/download/view, malformed/encrypted/oversized/active PDFs,
private storage/uploads, authorization for every recruitment model, admin
search/filter/inline/edit/delete behavior, review validation/auditing and CSRF.
The platform-dependent symlink test skips only when Windows denies symlink
creation; traversal/absolute-path confinement tests still execute.

Query assertions pass with 11 notifications and multiple posts: public listing
4 queries, notification detail 2, post detail 1, JSON listing 3. Review rendering
uses at most 3 queries with an authenticated RequestFactory request; normal
authenticated HTTP requests also perform existing account/session checks.

Browser verification used a running Django server and disposable PostgreSQL
fixtures (23 notifications/posts, one source and one temporary administrator):

- Public empty/populated listing, next-page navigation and deadline badges passed.
- Post-name search and closed-state filtering returned the expected records.
- Notification/post links, criteria and source evidence displayed correctly.
- Anonymous review access redirected to sign-in; authorized login returned to review.
- Review approval removed the post from the queue and displayed success.
- Admin post-name search and notification editing/saving displayed success.
- PDF download completed as `notification-1.pdf`; native Opera PDF viewing loaded
  one page displaying “Official recruitment notice”.
- The 390 px mobile post detail header, stacked criteria and wrapped actions were
  checked visually; an overlapping header was corrected and rechecked.
- GovMatch admin branding/navigation and secure sign-out were verified.

The in-app browser displayed a blank PDF viewer; native Opera rendering and the
download succeeded. This is a verification-browser limitation, not an assertion
that inline viewing works in every embedded browser. Temporary database records,
administrator/session/audit records and the private PDF were removed afterward.
Verification servers were stopped. PostgreSQL was initially stopped and was
started with permission. PDF tests require unsandboxed Windows Temp access in
this environment.

## Boundaries and remaining issues

No known application defects remain from Phase 5 verification. One Windows
symlink regression is unavailable without OS privilege, and embedded browsers
without a PDF viewer should use the download action.

The original `app/` FastAPI implementation and SQLite files were not modified or
used for migration. No existing SQLite data was copied. No scrapers, ingestion,
schedulers, eligibility-engine calls, candidate dashboards or Phase 6 work were
implemented. Phase 5 is ready for review; Phase 6 requires approval.

Branch: `django-migration`. The final response supplies the commit hash containing
this report (also available through `git log -1 --format=%H`).
