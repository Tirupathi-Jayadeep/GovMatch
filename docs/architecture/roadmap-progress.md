# Roadmap implementation progress

16 December 2026 · django-migration · Local implementation and rehearsal

Public deployment is still gated. This pass advances the engineering work while keeping the migrated application database, private archive and recruitment decisions outside deployment activity.

| Item | Implemented | Remaining acceptance |
| --- | --- | --- |
| R1 | Mailbox-first enrollment, verified recovery and isolated populated migration rehearsal | Staging provider test and operator cutover |
| R2 | Fresh password for local accounts. Existing mailbox proof for passwordless, MFA-enabled and privileged accounts. Separate destination proof for email changes, prior-address notification and other device revocation. Codes are isolated from login OTP and bound to account, device, action and destination where applicable. | Staging mail delivery, recovery and staff acceptance. Passwordless accounts use their existing verified mailbox as the confirmation channel. |
| R3 | Draft by default, separate publisher permission, review fingerprints for notification approval and rejection, atomic evidence and re-review on admin edits | Human review of all 64 pending notices, actual publisher assignment and editor/publisher rehearsal. Individual post approval still acts on the locked current post. |
| R4 | Independent notice pagination, coverage of unknown-confidence posts and offline measurement of extraction on retained labels | Three IBPS notices produced eight extracted roles. Zero of three labelled roles matched by exact normalized name, so the nine labelled age and degree fields could not be compared with matched predictions. Build an adjudicated multi-source holdout. |
| R5 | Capture deadline and application-link changes, deduplicate under a source lock and retire predecessors only through explicit lineage | Authority-issued cycle identifiers, policy for conflicting revision branches and disposition of legacy duplicate candidates |
| R6 | Preserve original decision evidence in an additive migration. Record new outputs with evaluator version and effective date. Keep mutable tracking separate and expose the record only through the owned result route. | Retention and deletion sign-off. Stored hashes cannot recover missing historical inputs. Versions preserve outputs without duplicating profile inputs. Existing account and recruitment cascades apply. |
| R7 | Dispatch enrollment, reset and sensitive-change mail after commit. Suppress stale evaluated matches at the outbox claim. Preserve recovery for ambiguous delivery. | SMTP acceptance and operational follow-up. Profile changes after the claim can still race an external mail send. |
| R8 | Optional pair budget and resumable matching by stable profile/post IDs | Benchmark representative load, agree freshness targets and validate any future incremental matching. Synchronous user recheck and full-catalogue enumeration retain their existing behavior. |
| R9 | Reuse the source HTTP client for discovered PDFs, sharing robots policy, timing and request budgets. Add a private PDF inventory audit. | Parser isolation, operator disposition of inventory findings and source-specific live load validation |
| R10 | Production connections default to no persistence. Remote PostgreSQL defaults to verifying the hostname and certificate. | Clean pinned deployment build and advisory review, operator grants, credentials, live certificate and proxy checks and remote CI |
| R11 | Read-only operations command reports mail backlog age, stuck claims, ingestion outcomes and expired throttle counts | Assign owners, agree recovery objectives, wire alerts and rehearse off-host restore |
| R12 | Correlated vacancy lookup prevents duplicated notice rows on search. Existing pagination and visibility filters remain. | Measure representative query plans and latency before adding indexes or cursor pagination. |
| R13 | Enrollment, sensitive confirmation and publication use explicit service boundaries. | Audit records and agree invariants before imposing additional database constraints. |
| R14 | New decisions store evaluator release 1 and an explicit effective date. Original decisions retain unknown provenance where applicable. | Validate future rule changes against approved policy evidence. No eligibility rule changes in this pass. |
| R15 | Retain the Django monolith and command processes. | Revisit worker infrastructure only after measured capacity or isolation needs. |

## Rehearsal commands

- Run `python manage.py migrate --plan` to inspect new schema and data-copy migrations. Test the upgrade on an isolated populated copy before release. Afterward, compare the original domain rows and new decision evidence separately. The historical Phase 10 whole-database fingerprint includes schema and permission tables and is specific to that checkpoint.
- Run `python manage.py operations_status` to collect read-only backlog and ingestion indicators.
- Run `python manage.py audit_recruitment_files` with authorized private storage access while ingestion and admin uploads are paused. It identifies missing or invalid references and counts unreferenced PDFs. Keep possible orphans for review.
- Use `python manage.py process_alerts --pair-limit 500` for a bounded match run. Resume using the IDs returned in `resume_after` with `--pair-limit 500 --after PROFILE_ID POST_ID`. A null cursor means the run reached the end. Keep the same user filter across batches. A separate full sweep can catch changes behind the cursor.
- Run `python scripts/measure_extraction_sample.py` to reproduce the small historical extraction check.
- Give named reviewers `recruitment.publish_notification` and the appropriate view permissions. Use the current review screen so it carries the fingerprint of the evidence reviewed.
- Keep additive schema during code rollback. Rehearse restores in separate databases. Hold registration and publication traffic if rolling back to code that lacks the corresponding controls.

## Local evidence

- An isolated populated PostgreSQL rehearsal upgraded the Phase 11 schema through the new migrations. Two synthetic users, one profile, one pending notice, one vacancy and one applied decision matched field for field before and after. The original decision evidence appeared in the new history table, the MFA and enrollment tables were initially empty and Django reported no pending migrations on the rehearsal database.
- A separate rolled-back query experiment used 2,400 synthetic approved notices and 19,200 vacancies. Both search shapes returned identical notice IDs. On one common vacancy term, the first 20 rows had a median PostgreSQL execution time of 65.577 ms for the old join and 17.746 ms for the new existence check. Each median uses five local runs after warm-up. This fixture deliberately has multiple matching vacancies per notice. It does not establish production latency or an index requirement.
- The 42 retained tests passed. Eligibility differential verification matched all 1,271 comparisons. SHA-256 verification passed for all 100 protected artifacts.
- The full isolated PostgreSQL regression ran 278 tests, with 277 passes and one existing Windows symlink skip. The subsequent focused run passed 20 tests covering the final deployment settings, publication and decision-evidence changes. Django checks, migration-model consistency, Ruff and synthetic `check --deploy` passed.
- The application database still matches the Phase 10 counts and payload fingerprint. The new migrations were applied only to isolated databases. No pending recruitment notice was published.
- The PDF inventory command passed its isolated regression. Its read-only check of application storage found 31 referenced PDFs, no missing or invalid references, and no unreferenced PDFs or skipped links.
- The final source release is `dist/govmatch-roadmap-20261216.zip`. Archive inspection checks the runtime modules, migrations, PDF inventory command, confirmation template and explicit lint policy.
- A fresh Windows Python 3.13 environment installed the declared runtime and verification dependencies from PyPI and passed `pip check`. The older development environment still contains the inherited Selenium constraint conflict. Requirements are still ranges, so this success applies to the resolved local install and does not substitute for a verified target-platform lock or advisory review.
- The newer Ruff release selected additional rules by default. The project now explicitly selects the same lint families used by its earlier verification environment, so both local versions enforce the established checks.
- Ingestion, PDF handling and deployment-configuration smoke tests passed on the clean dependencies with 50 passes and one existing Windows symlink skip. The clean-environment retained suite also passed its 42 tests and all 1,271 eligibility comparisons matched.
