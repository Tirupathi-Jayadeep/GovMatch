# Phase 6 inspection and implementation mapping

Baseline: `1330d52` on `django-migration`. Inspected `app/engine/eligibility.py`,
SQLModel Profile/Post/Notification/EligibilityResult, Django equivalents, FastAPI
dashboard/recheck and recruitment routes/templates, the golden dataset/script,
audit traceability, eligibility specification, ADR-0001/0002 and completed Django
phases. FastAPI persistence and alert side effects will not be imported by Django.

## Rules to preserve

| Rule | Existing behavior carried into the pure evaluator |
| --- | --- |
| Age | Completed years at explicit notification cut-off; missing DOB/max/cut-off or category is Check; inclusive max; minimum has no relaxation |
| Category | General/EWS +0, OBC +3, SC/ST +5; PwD totals 10/13/15, not double-counted; unknown category Check |
| Ex-servicemen | Above ordinary category limit requires service-duration manual review, not an invented +3 pass |
| Gender | Existing word-boundary/open-to-all parsing; missing restricted-profile gender Check; explicit mismatch fails |
| Education | Six-rank ladder and acronym rules, exact/specialized degree checks, existing partial/unparsed matching and explanations |
| Branch | Existing open patterns, comma-list/exact matching, substring ambiguity, missing-profile Check and explicit mismatch |
| Marks | Explicit percentage; CGPA-only requires manual conversion; SC/ST within 5% uses description relaxation marker or Check; missing/zero requirement preserves original behavior |
| State | Existing nationwide patterns, restricted phrases and escaped word-boundary state matching |
| Experience | Existing fresher/zero patterns; years/months/mixed units; numeric fallback; unknown requirement Check |
| Aggregation | False wins over None; otherwise all True passes. Reasons contain failed, uncertain or passed checks according to the final aggregate |
| Publication overrides | Cancellation/expired deadline override to Not Eligible; missing deadline and non-high confidence/review flag cap a passing aggregate to Check; all exact explanation strings retained |
| Clauses | Preserve verbatim containment check/page label and existing structured fallback; no fabricated new excerpt |
| Criteria hash | Preserve the exact 11-element SHA-256 input and existing zero/None normalization |

Inputs: profile DOB/category/PwD/ex-serviceman, gender, education level/degree,
branch, percentage/CGPA, state, experience; post age min/max, qualification text,
degree/branch, marks, description, gender/state restrictions, experience,
confidence/review flag, source clause/page; notification cut-off/deadline/status
and raw text. Verdicts remain `eligible`, `not_eligible`, `check`.

## Django mapping

- Pure dataclass inputs and copied deterministic rule methods in
  `eligibility/evaluator.py`; no Django, SQLModel, database, network or alert calls.
- ORM adaptation/ownership, locking, upsert, freshness and persistence live in
  `eligibility/services.py`. Profile/post uniqueness and application tracking
  fields remain intact. POST explicitly evaluates/re-evaluates; GET is read-only.
- Owned profile selection from post details, stored rule explanations, result
  detail and paginated previous-evaluation list use GovMatch templates. Existing
  design retains one latest result per profile/post, not a revision event log.
- Persist per-rule explanation snapshots and a separate input fingerprint. Widen
  bounded reason/clause storage to avoid PostgreSQL rejecting long existing
  explanations. No SQLite data migration.

## Discrepancies identified before implementation

1. Golden JSON has three extraction-labelled posts, no candidate inputs, dates,
   confidence or expected verdicts/check explanations. The existing script counts
   non-null labelled fields; it does not execute extraction or eligibility. Run it
   unchanged and report that limitation. A separate parity script uses these posts
   with explicit candidate/context fixtures and calls the original engine through
   a database-free recording session. No golden expected values are edited.
2. Original cache hash omits profile inputs, qualification text, description,
   confidence/review flag and evidence; its three-day reuse can miss deadline
   transitions. Keep `criteria_hash` byte-for-byte compatible; add a separate full
   input/date fingerprint for stale detection. This fixes cache integrity, not rules.
3. Source code differs from prose: CGPA is **not** converted automatically; age is
   completed years (a candidate a day older than a birthday can still have the same
   integer age); some unparsed degree pairs are hard failures; no raw text still
   allows the existing “Verbatim clause” label. Preserve these behaviors and
   document them, rather than silently revising the engine.
4. Original SQLite string lengths are not enforced like PostgreSQL VARCHAR.
   Long reasons/clauses can exceed the existing Django 1000/500 limits. Use TextField
   storage to preserve explanations without truncation.
5. The original publication overrides handle cancellation/expiry but do not
   downgrade `status=error`. A high-confidence, otherwise passing error-status
   notice can therefore be Eligible. Preserve parity, display a separate warning
   in Django and report this unresolved original rule behavior for approval.

No ingestion integration, application-status workflow, alerts/dashboard migration
or Phase 7 work is included.
