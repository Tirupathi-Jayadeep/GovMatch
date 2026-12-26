# Historical evidence review • 22 December 2026

Run `python manage.py triage_legacy --details` to examine pending completed imports. It uses the preserved seed list, the December phase 11 document inventory and local PDFs. Inspect the ledger before applying these counts to a different database.

| Evidence | Records | Next action |
| --- | ---: | --- |
| Demo seed links without evidence | 11 | Rediscover official circulars from scratch |
| IBPS directories | 9 | Follow individual issuer documents, consolidate four potential duplicate pairs |
| Missing underlying document | 13 | Recover the original and check its cycle |
| Supplement or amendment | 17 | Reconcile with the original vacancy and subsequent changes |
| Past registration window | 14 | Check for an explicit reopening before offering again |

All 31 available PDFs matched the retained official document hashes. A byte match cannot establish a current application window. No historical record independently demonstrated a current opening. No records were deleted or marked rejected. The default review queue excludes legacy imports and the historical view uses `/admin/review/?historical=1`. Publication blocks legacy records even after post confidence changes. Use a fresh reviewed official record with current terms.

Tests in `recruitment/test_triage_legacy.py` and `recruitment/test_districts.py` exercise temporal evidence, duplicate links, the two queue views and legacy text versus PDF integrity.
