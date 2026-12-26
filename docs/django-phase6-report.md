# Django Phase 6 — Eligibility engine integration

Completed on `django-migration`, 14 December 2026. Inspection and rule mapping:
[django-phase6-mapping.md](django-phase6-mapping.md).

## Architecture and candidate workflows

`eligibility/evaluator.py` contains framework-independent dataclass inputs and
the original deterministic rule bodies. The only adaptations are removal of
session lookups/persistence and injection of an explicit IST calendar date. It
imports neither Django nor SQLModel and performs no database or network access.

`eligibility/services.py` adapts loaded ORM values, checks ownership, locks the
owned profile, post and notification in a transaction, evaluates and upserts the
existing unique `(profile, post)` result. Locking the profile serializes concurrent
evaluations for that profile; the database unique constraint
remains in force. Re-evaluation retains application status, reference, notes and
applied date. No eligibility alerts or ingestion tasks are invoked.

| Route | Behavior |
| --- | --- |
| `/posts/<id>/eligibility/` | Authenticated, verified candidate GET profile selection / POST evaluation; only owned profiles appear or validate |
| `/eligibility/results/<id>/` | Owned persisted result, seven individual checks, failed/uncertain reasons, quoted evidence, timestamp and re-evaluation action |
| `/eligibility/history/` | Owned, paginated previous evaluations with freshness indicators; 20 rows per page |

Recruitment post details link to evaluation; the shared sidebar links to history.
GET never computes or persists a result. Missing/foreign records get the same
GovMatch 404 page. Database save errors return a generic 503 page; internal
details are logged server-side. POSTs retain Django CSRF protection.

The existing design stores the latest result for each profile/post pair. History
therefore lists those saved pairs, not a new append-only revision log. Saved
individual explanations and evidence describe the evaluation at its timestamp;
they are not silently recomputed against changed criteria during a GET.

## Rules preserved

- Completed age at the explicit cut-off, inclusive maximum and unrelaxed minimum.
- General/EWS +0, OBC +3, SC/ST +5; PwD totals 10/13/15; ex-servicemen above the
  ordinary category limit require military-service-duration verification.
- Six-level education hierarchy, acronym boundaries, exact/specialized degree
  handling and existing partial-match ambiguity.
- Branch/discipline exact, comma-list, open-pattern and ambiguous matching.
- Explicit percentage requirements; CGPA-only Check; existing SC/ST 5% relaxation
  keyword rule and manual-review fallback.
- Gender, domicile and experience checks, including missing inputs, word
  boundaries and experience month/year units.
- Failure > uncertainty > clear pass aggregation, exact reasons, cancellation and
  expired-deadline overrides, unknown-deadline/confidence/review caps.
- Original clause containment/page label and structured fallback.
- Original criteria SHA-256, including its existing zero/None normalization.

No rule behavior was silently changed. A separate full input/date fingerprint
detects profile edits, all verdict/evidence inputs and date transitions omitted
from the legacy hash. The criteria hash itself stays compatible. Old rows with no
fingerprint/check snapshots are explicitly stale and remain readable.

## Files and database changes

Created:

- `eligibility/evaluator.py`, `services.py`, `forms.py`, `views.py`, `urls.py`.
- `eligibility/parity.py`, `test_integration.py` and
  `scripts/evaluate_eligibility_parity.py`.
- `eligibility/migrations/0002_eligibilityresult_checks_and_more.py`.
- `templates/eligibility/{evaluate,result,history,unavailable}.html` and
  `static/eligibility.css`.
- `requirements-test.txt` for the original-engine SQLModel differential oracle;
  runtime evaluation does not depend on SQLModel.
- This report and the pre-implementation mapping.

Modified `eligibility/models.py`, `config/urls.py`, `templates/base.html` and
`templates/recruitment/post.html`.

Migration 0002 adds `checks` JSON and `input_hash`, and widens `reasons` and
`quoted_clause` to TextField so original explanations are not truncated or
rejected by PostgreSQL VARCHAR limits. The unique pair constraint and existing
records/application fields are preserved. No data migration or SQLite import was
performed. Prior migrations remain unchanged.

## Golden-set parity and tests

The existing golden dataset has three extraction-labelled posts, no candidate
inputs or expected verdicts. It was not edited. The new database-free oracle calls
the original `EligibilityEngine.check_post` through a recording session and also
compares individual checks; it never opens the original SQLite database.

`python scripts/evaluate_eligibility_parity.py`:

- 3 golden notifications × 8 explicit notification contexts × 31 candidate
  variants = **744 golden-post comparisons**.
- 17 supplemental criterion/evidence cases × 31 candidate variants =
  **527 additional comparisons**.
- **Zero mismatches** in final verdicts, individual outcomes/reasons (including age
  relaxation and education), aggregate explanations, quoted clauses and criteria
  hashes across all **1,271 comparisons**.

Supplemental contexts/fixtures are identified explicitly; they are not claimed as
pre-existing golden expected eligibility labels. This verifies migration parity,
not independent correctness of every original policy interpretation.

`python scripts/evaluate_golden_set.py` ran unchanged: 3 notifications, 9 fields,
reported precision/recall/F1 **100.0%**. That script only counts non-null labelled
fields; it does not execute extraction or eligibility and is not an accuracy
measurement of this integration.

| Required command | Actual result |
| --- | --- |
| `python manage.py check` | No issues, zero silenced |
| `python manage.py makemigrations --check --dry-run` | No changes detected |
| `python manage.py migrate` | Migration 0002 applied successfully; later verification: no migrations to apply |
| `python manage.py test --noinput` | **92 tests in 91.480 s; 91 passed, 1 existing Windows symlink-privilege skip; no failures/errors** |
| `python -m ruff check manage.py config/ accounts/ recruitment/ eligibility/ notifications/` | All checks passed |

28 new Phase 6 tests cover all seven criteria, all verdicts, boundaries,
relaxations, unknowns, legacy edge cases, source evidence, exact hash payload,
golden/supplemental parity, long stored explanations, owner-only access, orphan
profiles, multiple profiles, GET immutability, re-evaluation, date/profile/criteria
staleness, preservation of application fields, CSRF, generic errors, pagination,
constant-query history and two simultaneous PostgreSQL evaluations.

The concurrent test uses two independent database connections synchronized by a
barrier; both evaluations return the same row/verdict and only one unique pair
exists. The history test renders 20 of 23 records in **5 queries**, including the
existing authentication/session checks, with joined profiles/posts/notifications.

An initial full run failed a method test because its CSRF-enforcing client omitted
the token and correctly received 403 before the expected 405. The corrected test
sends a valid token; no protection was weakened. All 14 service/view integration
tests then passed, followed by the successful complete suite above.

## Manual verification

Verified through the running Django server with two disposable candidates, three
profiles, one notification and three posts:

- Public post evaluation action redirected anonymous access to login and returned
  to the requested evaluation page after sign-in.
- Profile selection showed only the signed-in candidate's two profiles.
- Eligible, Not Eligible and Check Required results rendered with exact reasons,
  seven rule explanations and page-labelled source evidence.
- Re-evaluation retained the same result URL rather than creating a duplicate.
- Editing the saved profile through the existing profile page made the older
  result stale; re-evaluation changed its verdict from Eligible to Not Eligible
  and removed the stale indicator.
- History showed the three own evaluated pairs and excluded the other candidate.
- Accessing the other candidate's result returned the generic GovMatch 404 page,
  with no record details or internal exception/debug output.
- Result tables were visually checked on desktop; the history layout was checked
  at 390 px with a horizontally scrollable table and intact navigation/actions.
- Secure sign-out completed. Temporary users, profiles, results, sessions and
  recruitment fixtures were removed; the verification server was stopped.

## Discrepancies and remaining limitations

Original behaviors preserved for parity and requiring a separate rule decision:

1. `status=error` alone does not cap an otherwise passing/high-confidence result.
   Django displays an explicit error-notification warning; application links are
   already suppressed by Phase 5. No new eligible fallback was introduced.
2. The original clause builder labels a supplied clause “Verbatim” when source
   raw text is missing. This label is preserved; users are directed to compare
   the evidence with the official notice.
3. Older prose describes automatic CGPA conversion and a different day-level age
   boundary; the actual engine uses CGPA-only Check and completed integer years.
   Source-code behavior is preserved, as are existing unparsed-degree outcomes.

The legacy cache omissions and PostgreSQL explanation-length incompatibility
were fixed in the adapter/storage without changing verdict logic. There is no
pre-existing labelled verdict dataset, so the 1,271 differential cases do not
establish independent domain accuracy. The existing Windows symlink test remains
unavailable without the OS privilege; all Phase 6 tests execute.

The FastAPI `app/`, original SQLite database, golden labels and original golden
script remain unchanged. No ingestion integration, alerts/application workflow
migration or Phase 7 work was begun.

Branch: `django-migration`. The final response supplies the commit hash containing
this report; obtain it locally with `git log -1 --format=%H`. Phase 7 awaits approval.
