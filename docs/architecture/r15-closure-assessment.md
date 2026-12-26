# R15 closure assessment

16 December 2026. Assessed the working tree before this documentation update.

**Disposition** · The local R15 checkpoint and isolated verification are complete. Operational staging and application rollout remain open. The R15 infrastructure decision remains to use the Django monolith and management commands until measured workload justifies a separate service.

## Git and release evidence

- At assessment intake, `django-migration` pointed to `3b1cc533b616038c6315592fb768345adc17518c` (Phase 11 audit). The preceding import is `a2f574b`. The local `main` is `5294755`. No remote or staged changes were present. The authorized R15 implementation commit is `bba214cc3f0d2f091e36d5a6f79602aef388ddb8`. The working tree was clean immediately after that commit.
- At intake there were **39 modified tracked files and 23 untracked files**. This assessment adds three untracked documents and updates two existing untracked documents. The inventory below records all 62 intake paths.
- The existing 291-member source archive has SHA-256 `ad2586e0a7f19b7cd51a2030caac06386299093948d5042153754f24fa3f4c38`. Every changed or new application, configuration, tooling, migration and test file compared equal to the packaged file after line-ending normalization. README and improvement roadmap text differed, and the context and product-vision documents were absent. The later product links resolve from README, project context and roadmap in the working tree. Rebuild from the approved revision to refresh the documentation and record the revision and test evidence.

### Intake inventory

All names below are relative to the repository. The status applies to the whole row.

| Scope | Status | Paths |
| --- | --- | --- |
| Account application | Modified | `accounts/challenges.py`, `accounts/email.py`, `accounts/forms.py`, `accounts/models.py`, `accounts/urls.py`, `accounts/views.py` |
| Account application | Untracked | `accounts/enrollment.py`, `accounts/reauthentication.py` |
| Runtime configuration | Modified | `.env.example`, `config/settings.py`, `pyproject.toml` |
| Eligibility application | Modified | `eligibility/models.py`, `eligibility/services.py`, `eligibility/views.py` |
| Notification application and commands | Modified | `notifications/management/commands/process_alerts.py`, `notifications/services.py` |
| Notification operations | Untracked | `notifications/management/commands/operations_status.py` |
| Recruitment application | Modified | `recruitment/admin.py`, `recruitment/ingestion/persistence.py`, `recruitment/ingestion/runner.py`, `recruitment/ingestion/scrapers/base.py`, `recruitment/ingestion/scrapers/ibps.py`, `recruitment/ingestion/scrapers/rrb.py`, `recruitment/ingestion/scrapers/ssc.py`, `recruitment/ingestion/scrapers/tnpsc.py`, `recruitment/models.py`, `recruitment/views.py` |
| Recruitment application and tools | Untracked | `recruitment/review.py`, `recruitment/management/commands/audit_recruitment_files.py`, `scripts/measure_extraction_sample.py` |
| Templates | Modified | `templates/accounts/register.html`, `templates/accounts/settings.html`, `templates/admin/recruitment/notification/change_form.html`, `templates/eligibility/result.html`, `templates/recruitment/review.html` |
| Templates | Untracked | `templates/accounts/complete_registration.html`, `templates/accounts/confirmation_fields.html` |
| Migrations | Untracked | `accounts/migrations/0005_pendingenrollment.py`, `accounts/migrations/0006_sensitiveactionchallenge.py`, `eligibility/migrations/0004_decisionversion.py`, `recruitment/migrations/0004_alter_notification_review_state.py`, `recruitment/migrations/0005_alter_notification_options.py` |
| Tests | Modified | `accounts/test_hardening.py`, `accounts/tests.py`, `config/test_hardening.py`, `eligibility/test_integration.py`, `eligibility/tests.py`, `notifications/test_phase8.py`, `notifications/tests.py`, `recruitment/test_ingestion.py`, `recruitment/test_management.py` |
| Tests | Untracked | `accounts/test_enrollment.py`, `accounts/test_reauthentication.py` |
| Documentation | Modified | `README.md` |
| Documentation | Untracked | `PROJECT_CONTEXT.md`, `docs/architecture/current-state-assessment.md`, `docs/architecture/improvement-roadmap.md`, `docs/architecture/production-readiness-gap-analysis.md`, `docs/architecture/r1-registration-design.md`, `docs/architecture/roadmap-progress.md`, `docs/architecture/technical-risk-register.md`, `docs/product-vision.md` |

## Migration review

The read-only application database plan lists exactly these five operations. Django reports no uncaptured model changes. All DDL and data migration conclusions below are from source and prior rehearsal evidence.

| Migration | Effect | Rehearsal assertion or rollout risk |
| --- | --- | --- |
| accounts 0005 | Creates pending enrollment storage with unique email, expiry index and nullable original user identifier | No account backfill. Confirm empty initial table and unchanged user rows. Existing unverified accounts must restart enrollment, and all old registration workers must be drained at cutover. |
| accounts 0006 | Adds a separate sensitive-action challenge table with one row per user and a user FK | No credential or session rewrite. Verify an empty initial table, active verified-user settings tests and expiry/account deletion behavior in staging. |
| eligibility 0004 | Creates decision versions and copies existing decision evidence through historical models on the migration database alias. Iterates and inserts in batches of 500. | The PostgreSQL migration is atomic by default. Preserve the 107 preexisting decisions one for one under the current unchanged snapshot, with exact checked time, full-precision serialized last verification where present, and null rule/effective date for unknown provenance. Compare each existing result row and tracking field before and after. Versions follow result deletion through a cascade. Reverse Python is a no-op and reversing the schema would drop version history. Keep the additive table on application rollback. |
| recruitment 0004 | Changes the Django default for new notification review state to pending | Existing state is preserved. Confirm all 64 existing notices remain pending and fresh ORM/admin inserts enter review. Older application processes still carry the old default, so drain them before opening writes. |
| recruitment 0005 | Declares the publication permission in model options | Django creates the permission through its post-migrate hook. Verify the permission exists and editor-only access cannot approve/reject. Named grants are an operator step. The migration itself assigns no reviewer roles. |

The synthetic rehearsal provided basic migration-order evidence. The authorized populated rehearsal below verifies the full 107-decision copy on the unchanged Phase 10 snapshot. An intentionally changed schema or permission count makes the old whole-database fingerprint unsuitable for equality against the upgraded clone. Staging still needs timing under its own connection load, backup and operational conditions.

## Verification and discrepancy

| Check | Finding |
| --- | --- |
| Historical Django full suite | 278 collected, 277 passed, one existing Windows symlink skip. Subsequent 20 focused checks, one later PDF inventory test, and a clean-dependency run of 51 focused checks (50 passed, same skip) are separately scoped results. |
| Final Django suite | 280 discovered and run, **279 passed**, zero failures, one skip. The Windows host could not create the symlink for `test_symlink_escape_rejected_if_supported`. The run used the clean Python 3.13 environment and a separate fixture database. |
| Current independent verification | Django check and model drift check passed. Ruff passed. Retained tests 42/42. Eligibility parity 744 golden-comparison cases + 527 supplemental comparisons with zero mismatches. These evaluate behavior preservation independently of extraction-label accuracy. |
| Current preservation | Protected checks 100/100. Read-only application database comparison matched the Phase 10 counts and payload fingerprint exactly. No migrations applied. |
| Extraction benchmark | The three existing extraction-label/PDF pairs describe different recruitments. The previous exact-role comparison remains a reproducible diagnostic of those inputs, with no accuracy conclusion. Preserve the original dataset and build a separate adjudicated manifest. |

## Authorized closure verification

- The checkpoint commit contains the reviewed implementation, five migrations, tests and documentation. Generated packages and protected inputs were outside its path list.
- A read-only PostgreSQL dump was streamed to `govmatch_r15_rehearsal_265b3ef1f736489c9a10371daf46bc27`, a newly allocated disposable clone with public connection access revoked. Its 22-table fingerprint matched the Phase 10 database before upgrade. Exactly the five listed migrations ran on the clone in approximately 0.58 seconds locally, and the clone's subsequent migration check passed. The clone is retained locally for review.
- All preexisting domain rows matched after migration, including accounts, ownership, tracking and migration ledger rows. All 64 notices remained pending. The enrollment and challenge tables started empty. Each of the 107 existing eligibility results has exactly one matching version, including the original checked time and evidence fields, with unknown rule version and effective date preserved as null.
- The clone has 75 validated key and check constraints and no invalid or unready indexes. Each of the 24 ORM foreign-key and one-to-one relationship checks found zero orphans. A restored tracking-state check uses equivalent per-item casts. The other original constraints matched their source definitions. Migration metadata, three content types and 13 permission definitions were added. No user or group grants were added.
- Two verification assertions failed initially due to the harness. The first expected five permission definitions, whereas three new models contribute four each and publication adds one. The second compared constraint serialization literally and flagged the equivalent cast change introduced by dump/restore. A read-only validation of the same upgraded clone confirmed the exact permission set and equivalent tracking-state constraint. No migration was reapplied and no application code changed.
- The full Django suite completed in 389.082 seconds on `govmatch_verify_ba9292bd900c4216bc96cedd2e6556ce`, a fresh test database distinct from the populated rehearsal. The existing runner retains the fixture database. The outbox claim test emitted its operator-review message during the run. The suite finished successfully. All 42 retained tests passed, all 1,271 parity cases matched and all 100 protected artifacts verified.
- The original application database matched its Phase 10 fingerprint both before rehearsal and after the full suite. SHA-256 `78c13e9653ff31b4c7e855152bddf9c22d31b3b08c297e736033075d61ab4041`. The same five migrations remain pending there.
- The follow-up Git commit records verification evidence in this assessment and `PROJECT_CONTEXT.md` only. The R15 implementation revision under test remains `bba214cc3f0d2f091e36d5a6f79602aef388ddb8`. No generated package or database artifact was committed. R16 phase 0 awaits separate approval.
