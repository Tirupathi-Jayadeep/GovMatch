# Phase 10 initial read-only migration audit

Subsequent status: conservative archival was approved and preserved. The user
then explicitly authorized final execution from `3ed9fb5`. The ledger migration
and 289-record import have completed, with 246 records remaining privately
archived. The findings below preserve the initial audit state, not current gates.
See the final report and post-import reconciliation for actual execution evidence.

15 December 2026, Asia/Calcutta. **Migration blocked; no database writes authorized
past the audit gate until the ownership decisions below are approved.**

Inspected Phase 9 report/security audit/operations, Phase 7.5 handoff, Phase 6
mapping, active Django models/migrations, frozen SQLModel definitions/password
implementation, actual SQLite schema/foreign keys and PostgreSQL records. There
is no pre-existing Phase 10 importer or plan. Branch is `django-migration`, initial
working tree clean, HEAD is approved Phase 9
`57656e635996ccb6b1affa721037f40e725faf3d`. `main` remains
`52947557caac1256128984199064bfc3b371b9e9`.

## Databases identified before changes

- Source: `C:\Users\admin\Downloads\GovMatch\govmatch.db`, 1,171,456 bytes,
  SHA-256 `dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40`.
  Opened using SQLite URI `mode=ro&immutable=1` plus `PRAGMA query_only=ON`.
  No WAL or journal sidecars present. `integrity_check=ok`; declared foreign-key
  check reports no violations. Actual schema differs from some SQLModel declarations:
  eligibility/session/user relationships and uniqueness are not all enforced in
  SQLite; manual relationship checks are necessary.
- Target: configured Django PostgreSQL `govmatch_db`, `127.0.0.1:5432`, server
  17.12. Inspection used a repeatable-read, read-only transaction. Domain tables
  currently contain zero rows; this was measured, not assumed. Django has 64
  permissions and 16 content types. Previously retained `govmatch_verify_*`
  databases are separate verification targets and must not be mistaken for this
  configured application database or cleaned up.
- No source/target database, table, PDF, golden data or runtime implementation has
  been modified by this audit. Backup files and documentation are separate outputs.

| Source table | Source rows | Target model | Existing domain rows |
| --- | ---: | --- | ---: |
| users | 2 | accounts.User | 0 |
| user_sessions | 6 | accounts.UserSession | 0 |
| profiles | 2 | accounts.Profile | 0 |
| sources | 8 | recruitment.Source | 0 |
| notifications | 66 | recruitment.Notification | 0 |
| posts | 141 | recruitment.Post | 0 |
| eligibility_results | 282 | eligibility.EligibilityResult | 0 |
| alerts | 28 | notifications.Alert | 0 |
| alembic_version | 1 | Preserve as migration evidence, never execute | Not a Django domain model |

No missing declared relationships or manually checked eligibility/session links
were found; no duplicate profile/post evaluations were found. Current target has
no domain ID/natural-key collisions. Recheck this under the final import lock;
do not assume these counts remain true while Django is running.

## Blocking ownership decisions

1. **All 28 alerts (source IDs 1–28) have `user_id=NULL`.** Django Alert requires
   an owner. Fifteen reference posts (alert IDs 1–15); thirteen are notification-only
   (IDs 16–28). No record identifies a recipient. Matching a notification/post or
   evaluation is not proof of ownership. Never broadcast or assign these to a
   candidate/admin merely to satisfy a nonnullable foreign key.
2. **Profile 1 has `user_id=NULL` and 141 historical evaluations**, including the
   only two applied records: eligibility IDs 1 and 6, referencing posts 1 and 6.
   Profile 2 belongs to source user 2 and has the other 141 evaluations. Nullable
   profile ownership can be preserved in Django, but making profile 1/history
   visible under a person would require authoritative ownership evidence.
3. **All six legacy sessions are active, have no expiry, and contain short token
   values rather than the expected 64-character stored digests.** Do not transfer
   active authentication. Propose retaining metadata as inactive historical
   sessions with one-way token transformation and a documented forced re-login;
   originals remain only in the access-controlled source/backup. Approval is
   needed for this explicit security transformation, not silent deletion.

4. **Notification IDs 17 and 18 fail official-URL validation**, affecting one post
   each. Do not weaken the validator, invent official links or silently suppress
   the original values.
5. **32 posts have reversed age ranges (`age_min > age_max`)**, affecting 64
   historical evaluations and nine notifications. IDs:
   `53,54,55,56,57,59,60,61,62,67,68,69,70,71,74,75,76,77,78,84,85,86,87,94,95,96,97,98,104,123,124,125`.
   Notification IDs: `31,33,35,38,40,41,44,48,59`. These fail Django validation;
   setting needs-review alone does not make invalid numeric fields valid.
   Preserve original criteria and history; require authoritative corrections or
   explicit archival of the affected graph. No history has been reevaluated.

Recommended decision for approval: preserve unowned profile/history unchanged and
unassigned; preserve all 28 unowned alerts in a dedicated private legacy archive
with source IDs and exact payloads, inaccessible through candidate Alert views;
retain all six sessions only as inactive history. Archive implementation must have
its own reconciliation/ledger and tests. An alternative is an evidence-backed
per-record owner mapping supplied by the data owner. No guess, exclusion, archive
schema or owner assignment has been executed.
Invalid recruitment and dependent history additionally require an approved private
preservation archive or evidence-backed field corrections with original snapshots.
An archive is not ordinary candidate-visible recruitment/history and must be
reported separately; it cannot be presented as a fully reconciled normal import.

## Other migration requirements

Two password hashes use the original custom PBKDF2 serialization. Default Django
hashers do not accept it unchanged. Implement a bounded, tested compatibility
hasher or approved equivalent conversion with successful-login upgrade; never
hash the serialized hash as a new password or claim a real login was verified
without a known password. Preserve roles/verification/preferences; admin role is
not evidence of Django superuser status. No current OTP/reset/OAuth values are
populated, but explicit rules for those fields remain necessary.
Both hashes are structurally valid 600,000-iteration legacy PBKDF2 hashes, 118
characters long; Django's actual `identify_hasher` rejects each original format.
No passwords or tokens were logged. No additional source string-length overflow,
required-NULL mismatch beyond the 28 alert owners, invalid source-page value,
negative vacancy or out-of-range marks was found. No normalized-email duplicate
or alert-to-post/notification mismatch was found.

All **31 original PDFs exist, are readable by PyMuPDF and unencrypted**. Each maps
to one of 31 notification references; 35 other notifications have no PDF path.
There are no missing referenced or unreferenced original files. Copy, never move,
to private Django storage only after the audit/dry-run gate passes; retain a
source-ID/path/checksum mapping. Existing protected hashes must stay unchanged.

## Safe strategy and stop boundary

First create and verify access-controlled SQLite and PostgreSQL backups without
database modifications. A PostgreSQL 17 client installation was located beside
the running server at `C:\Users\admin\PostgreSQL\17\pgsql\bin`; it is not on PATH.
This resolves the Phase 9 backup-tool discovery limitation, but is not evidence
that a backup or restore has already succeeded.

Subsequent read-only backup work succeeded: SQLite copy integrity/hash/counts and
PostgreSQL custom archive TOC/full SQL readability were verified. Locations,
timestamps, sizes and hashes are in the
[recovery guide](django-phase10-recovery-guide.md). No restore was executed.
The initial uncertainty above records the state before that verification.

After explicit conflict decisions, implement an ORM importer with explicit source
and target, immutable source identity, full field/relationship mapping, bounded
batches, source-ID ledger, deterministic logical matching and transactional
rollback. Dry-run must execute no database/file writes and report all unresolved
records. Do not recalculate historical results or invent historical fingerprints.
Actual writes require verified backups and zero unresolved critical conflicts.
Preserve existing target records; a later target change invalidates this audit's
empty-domain assumption. No partial import is appropriate while these decisions
are unresolved.

**Stop requested by the Phase 10 instructions is in effect.** Remaining work here
is read-only evidence, backup verification and documentation; no migration utility,
schema migration, import, data exclusion or candidate ownership change is run.
