# Phase 7.5 legacy behavior handoff

Baseline: `df567b38b77a078a1d6171c75dfb551ea0701ff5` on `django-migration`.
This phase retires the old web application; it does not implement Phase 8.

## Archive policy

`legacy-reference/` contains exact byte copies of the unresolved implementation
and mixed test suites, with `.txt` appended to each original filename. They are
not importable Python modules, are not pytest inputs and do not provide routes
or scheduled jobs. Original paths, SHA-256 digests and deleted-file inventory are
recorded in `django-phase7.5-integrity.json`. Git history retains all other deleted
source. Text-normalized hashes additionally support cross-platform checkouts.

The two retired authentication/settings test modules were deleted. The nine mixed
suites were archived, not reported as passing or silently skipped. Independent
engine suites remain active. Ten framework-independent cases were copied
unchanged from the mixed operations/ingestion suites into
`tests/test_reference_contracts.py`, covering model uniqueness, migration evidence,
form validation, IST handling, age/qualification/multiple-post extraction,
reservation percentages, missing deadlines and the shared mock email utility. Cleanup tests additionally cover
packaging safety and runtime isolation. Existing Django security/review/ingestion
tests remain unchanged; archiving is not a claim of complete old-suite equivalence.

## Behavior for Phase 8 or later

| Original reference | Behavior to decide/migrate | Requirements and old pitfalls |
| --- | --- | --- |
| `app/routers/alerts.py` | Candidate alert list, active count, show-all mode, dismissal and dismiss-all, notification/post/application links | Preserve ownership isolation and CSRF. Missing references must be handled. |
| `app/routers/dashboard.py` | Default eligible verdict view, profile selection, grouped jobs; text, source, verdict, status, education, sector, job-type, location and deadline filters; sorting/pagination; recheck | New implementation must use Django's approved/current publication policy and existing evaluator. Classification helpers are heuristics, not authoritative criteria. |
| Same dashboard reference and `applied.html` | Saved/applied/ignored/pending transitions; applied timestamp, reference and notes; applied-job display | Preserve result ownership and historical application fields during Phase 10. Do not automatically recreate legacy status transitions. |
| `app/ingestion/runner.py` | Evaluate candidate profiles on discovery; new eligible alerts; changed criteria/corrigendum rechecks and alerts; deadline reminders for saved/applied jobs within 0–7 days | Legacy dedup often uses post/type without user ownership; date.today uses host time. Those are evidence of behavior, not patterns to copy. Respect notification preferences, IST, verified publication and per-user dedup when designing the later phase. |
| Same runner | Twelve-hour APScheduler job | Intentionally retired. No web-process scheduler or production task was installed. Use separately approved external scheduling. |
| `app/seed.py` | Sample profiles/sources/notifications/posts/results/alerts and force-reseed | Development fixture reference only. Never execute against protected SQLite or production PostgreSQL. |
| Three archived templates | Dashboard, applied-job and alert presentation/navigation | Reference for later GovMatch design; no Django feature or route added here. |
| Nine archived mixed test modules | HTTP access isolation, cookie/session/OTP/CSRF regressions, applied tracking/alerts, old scheduler transactions, extraction and packaging contracts | Useful acceptance cases remain visible. Port relevant HTTP/alert cases with the corresponding later feature; do not revive FastAPI to execute them. |

`app/schemas/forms.py` remains unchanged because its bounded marks, DOB, name,
email and password-confirmation validation is useful independent reference. Its
validation test remains active. `app/services/email.py` remains unchanged as a
framework-independent Console/Mock/SMTP abstraction; Django uses `accounts/email.py`.
Neither requires FastAPI. No shared utility was deleted merely for its old caller.

## Phase 10 evidence

Preserve `govmatch.db`, all `data/pdfs/`, SQLModel definitions, the complete legacy
database patch logic and Alembic history. `app/database.py` contains schema changes
not represented in Alembic. Preserve password hashing in `app/security.py`, legacy
PDF path conventions in `app/ingestion/pdf.py` and timezone semantics. These files
are reference-only; never run create-table/upgrade/seed functions on the database.

Legacy password hashes use PBKDF2-HMAC-SHA256 with a custom serialized format;
decide conversion/compatibility/reset behavior explicitly during migration.
Do not assume Django can consume the hashes unchanged. Do not silently adopt
orphan profiles, transfer active sessions/OTPs, truncate historical fields or
reinterpret unknown eligibility evidence as verified data.

No Phase 10 importer exists yet. Keeping this evidence does not endorse executing
historical migrations; migration must inspect a read-only source and use explicit
validated mappings and reconciliation in its own approved phase.

## Remaining legacy names

FastAPI/Starlette references remain in byte-frozen `app/security.py`, archived text,
historical reports/ADRs and original project documents. SQLModel imports remain in
the original oracle/model graph and reference tests. Alembic files remain historical
evidence. `app/ingestion/pdf.py` and its original classifier/domain helper remain frozen
reference evidence; this download module must not execute and is not a runtime service.
No retained legacy web module is registered in Django or imported at startup.
