# Phase 10 import executor and prerequisite audit

15 December 2026, Asia/Calcutta. Preparation starts at
`0ba2443cf03f115f3efa48efda74a7bc8a75ea31` on `django-migration`.
**Final authorization was subsequently granted and the import committed once:**
289 inserted, 246 privately archived, zero reused. See the final report and
`django-phase10-import-execution.json` for actual evidence.

## Credentials

The original `app/security.py` uses PBKDF2-HMAC-SHA256, 600,000 iterations,
16 bytes of binary salt and a hexadecimal digest. Its encoding is not Django's
PBKDF2 encoding: treating the hexadecimal salt as text would reject valid passwords.
`accounts/hashers.py` validates the exact legacy format and wraps it with the
`gmlegacy$` algorithm marker. The resulting 127-character value fits the existing
128-character Django password field without changing the digest or salt.

Django's preferred hasher remains first. Successful authentication of a controlled
legacy account upgrades its password through Django's normal mechanism; failed
authentication does not update it. Tests extract only the frozen original hash
functions through AST, avoiding legacy application/database initialization. They
cover original/Django agreement, Unicode, wrong passwords, malformed encodings,
iteration bounds, masked summaries and upgrade on successful authentication.

Both proposed real accounts have supported formats; the reset-required list is
empty. Their plaintext passwords are unknown: no actual-account password login
was attempted and compatibility is demonstrated with controlled accounts. No
real hash is printed, committed, reset or rewritten. Active OTP/reset credentials
would block preparation rather than silently transfer authentication capability.

## Authorization and publication

All 289 typed proposals pass model validation and explicit parent-ID mapping.
The one owned profile is source Profile 2, owned by User 2; all 107 proposed
evaluations retain that ownership through their profile and mapped post.
No alert or legacy session is inserted. The 246 archive dispositions never enter
the active operations list. Archived Profile 1, its Applied records, invalid
notifications and reversed-age posts remain private with their dependent history.

Legacy role, verification, two-factor preference and notification preferences are
preserved, but neither account receives staff, superuser, groups or permissions.
Both proposed accounts are active; the legacy schema has no disabled flag.
All 64 notifications are pending review, retaining valid original official URLs;
all eight sources are disabled for ingestion. No approval, publication, schedule,
mail delivery or historical eligibility recalculation is triggered. Existing
candidate publication/owner checks and private-file route protections are tested.

## Ordering, identity and nonoverwrite rules

`recruitment/legacy_import.py` prepares typed values in dependency order: users,
sources, profiles, notifications, posts, evaluations. Source IDs map explicitly to
target IDs; primary-key equality alone never establishes logical identity.
Equivalent existing logical rows can be reused; unrelated ID collisions allocate
unused IDs. Ambiguous identities, conflicting payloads or ownership, failed model
validation, unknown parents and changed target snapshots stop execution. The
preparation report lists per-record source/model/target/action mappings and safe
failure codes; candidate values and password encodings stay out of reports.

The synthetic `execute_in_test_database` entry point retains its exact fresh-test
database/environment fence and unconditionally rejects the real source. After
explicit final authorization, `execute_approved_import` and the separate
`import_approved_legacy` command dispatch to the same audited transaction core.
They require checkpoint 3ed9fb5, exact source/archive/policy hashes, the local
`govmatch_db` target, 289 inserts/zero reuses/246 archives/31 PDFs, applied ledger
schema, zero conflicts, 64 pending notifications and zero privilege grants. The
reviewed complete plan and target SHA-256 are pinned. Authorization tests reject
changed counts, policy, archive, destination, schema gates and approval pins before
any write. The original planning command has no execute flag.

## Transactions, retry and recovery

The synthetic executor uses one PostgreSQL atomic transaction, a snapshot-keyed
advisory transaction lock and write-conflicting locks on the six domain tables.
It checks the complete target fingerprint after locking. Inserts use `create`,
never update/upsert unrelated records; reused rows must still be equivalent.
Failures identify table/source ID without exposing database exception payloads.

The staged ledger has a unique source-snapshot run and unique table/source-ID
entries. Every source row, including archives and Alembic evidence, gets a
disposition; relationships and source/target mappings remain auditable. An
aggregate SHA-256 covers ledger mapping entries. Completion records policy and
archive identity. Replay verifies that ledger and target relationships, creates
no duplicates and preserves legitimate later password/application changes.
Missing targets, corrupted ledger mappings and changed ownership stop retry.
Two-connection concurrency, interruption/rollback/retry and unrelated-data tests
exercise these properties with synthetic PostgreSQL fixtures.

Explicit-ID inserts advance sequences without lowering existing sequence values.
PostgreSQL sequence advancement is not transactional; interruption may leave
harmless sequence gaps. There is no destructive automatic rollback, database
recreation, DROP or TRUNCATE operation.

## PDF handling

All 31 source PDFs and references pass the read-only plan. Destination paths are
private-storage-relative, snapshot-qualified and checked for overlap, traversal,
links, junctions and conflicting files. Original paths/files are unchanged.
All 31 real copies have now been created and reconciled byte-for-byte after
explicit approval. The synthetic and approved entry points use the same copier; it
hashes source and staged output, publishes an exclusive new file, and never
overwrites an existing different file. Byte-identical files are reused on retry.

Files cannot participate in a PostgreSQL rollback: a failed synthetic transaction
can leave verified, unreferenced private copies. Tests confirm safe retry reuses
those copies; no automatic deletion risks unrelated files. Pending notifications
do not expose copies to candidates. The approved real importer retains this explicit recovery policy. The actual
first attempt completed without failure or recovery; filesystem/database atomicity
is not claimed.

## Final approved execution and current state

The reviewed ledger migration was applied alone to `govmatch_db`, after a new
private PostgreSQL backup. Original rows remained unchanged; normal Django
metadata additions were expected. System checks, migration consistency and
`migrate --check` now pass. The immediate pre-import dry-run reproduced all 289
approved mappings and found no conflict. The pinned one-shot import then committed
289 rows, 31 PDF copies and a complete 536-entry ledger, on its first attempt.

Post-import verification compares every stored typed payload and parent mapping,
checks ledger checksum/dispositions and verifies original rows, source evidence,
backups, all 246 archive records, pending publication and actual-user isolation.
There is no imported alert, usable old session, staff/superuser/group grant or
historical eligibility reevaluation. A second real import is rejected because no
new inserts remain; this was checked read-only, without rerunning execution.
The synthetic core retains idempotent completed-run replay and safe recovery tests.

Current evidence is in `django-phase10-postimport-reconciliation.json`; historical
preparation reports retain their earlier deliberately disabled state. Publication
review, administrative provisioning, real password login and production restore
are separate actions and have not been performed.
