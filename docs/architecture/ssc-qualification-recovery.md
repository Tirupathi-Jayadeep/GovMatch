# SSC Phase XIV qualification recovery • 22 December 2026

The [official candidate search](https://ssc.gov.in/rhq-selection-post/rhq-post-details) exposes a public post directory, a paginated region search and individual subject descriptions. The local collector follows those published filters. It does not authenticate or process candidate accounts. The HTTP client enforces public HTTPS hosts, robots checks, bounded responses, request budgets and pacing. Search POSTs are limited to the fixed read-only SSC candidate endpoint and reject redirects.

## Reproduction

Use the local project environment with the pinned research packets present.

1. Run `python manage.py recover_ssc_qualifications --directory` to read both directory boundaries and all nine regions. Each search page uses the portal's ten-row limit. Every listed code must reconcile to one row in its original region. Unexpected page totals, duplicate or foreign codes, changed stable fields or a changed link set stop replacement.
2. Run `python manage.py recover_ssc_qualifications --fetch 80` until the pending count reaches zero. Batches store each successfully linked response before continuing. Existing descriptions are reused. This operation fills missing records only. A fresh environment or separate evidence directory is needed for a new observation. A changed description is flagged in review.
3. Run `python manage.py recover_ssc_qualifications` for the inventory or add `--code NR10326` to inspect one code. The [staff evidence view](http://127.0.0.1:8000/admin/review/ssc/) supports code, title, department and review filters. Staff need post-view permission. It reads local files only and has no approval action.
4. Try `python manage.py preview_ssc_routes NR10326 --degree BSc --branch Agriculture --dob 2001-01-01`. Only the second route matches the branch. The date falls outside the base birth window. No concession or current application status is inferred.

## Clause review • 23 December 2026

All 291 descriptions outside the 61 conditional summaries now have source-bound annotations. The command reports 917 clauses, 118 posts with multiple alternatives, 246 service periods and 20 posts marked for interpretation. These are historical evidence counts and include cancelled records. The frozen reconciliation metric for 325 missing summaries refers to the older structured summary format. Of those, 291 have clause maps, 33 were withdrawn and CR10226 remains isolated.

Use the staff review group **Clauses needing interpretation** to inspect uncertain scope. Open the original text to check order and punctuation. Staff can also run `python manage.py preview_ssc_routes WR13326 --dob 2001-01-01 --experience "18 months"`. This falls short of the diploma route's 24 months and meets the bachelor's route's 12 months on duration alone. Check degree, recognition, duties, dates and later amendments manually. For SR14126, the shared year of handloom work is included within each route's total. For KK11826, read the laboratory clarification alongside the experience clause.

Each map uses offsets into the whitespace-normalized description after matching both the subject ID and the original text hash. Scope zero applies across alternatives. Positive integers label separate alternatives. Grouping rejects overlaps, omitted content, skipped route numbers and durations attached to other clause types. A changed receipt disables the associated mapping. The preview excludes cancelled and withdrawn records. No mapping grants a candidate decision.

## Receipts and review boundaries on 22 December

The public response inventory matched 353 of 386 historical codes. The 33 absences exactly match recorded withdrawals. All three cancelled codes still appeared in the directory. Official cancellation notices override that listing. CR10226 has matching parent and vacancy identifiers but the qualification child says CR26. The collector isolated that discrepancy. No qualification was attached by inference.

The remaining 352 distinct subject IDs returned 352 descriptions. All seven previously reviewed texts retained their prior hashes. Another 54 education and service summaries were transcribed with explicit alternatives where supported. That gives 61 conditional records, including two cancelled records, and 291 unreviewed descriptions. Of 325 codes without structured qualification routes, 291 have the raw text, 33 are withdrawn and one has a child identity conflict. Missing formal requirements must never be filled from the exam level.

Directory display names and PDF titles differed for ten records. Department strings differed for 347, often because of missing labels or additional location text. Staff see both strings where available. These counts describe textual differences, not confirmed employer changes. Identifiers establish the document relationship only. Cross-check duties, skill requirements, recognition, equivalence and amendments before using any route for decisions.

The local `logs/ssc-phase-xiv/` directory contains the response evidence. The repository records the stable directory checksum and code-to-subject IDs and text hashes in `ssc_manifest.py`. The original source snapshot remains separately pinned. The historical route preview uses those frozen summaries, not a live claim of unchanged terms. This work neither publishes posts nor creates candidate alerts.
