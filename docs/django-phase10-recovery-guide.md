# Phase 10 backup, archive and post-import recovery guide

The final authorized ledger migration and 289-record import committed on their first attempt. No database restoration, rollback or blind retry occurred. All 246 archived records remain private. Do not delete these
backups or overwrite the original SQLite/target PostgreSQL database.

## Verified backups

Created 15 December 2026 at 01:22:13 IST in this local access-controlled directory:

`C:\Users\admin\Downloads\GovMatch\.phase10-backups-20261215T012213-65b95ef4.tmp`

Inheritance was disabled; only the current Windows user and SYSTEM have full
control. The directory is intentionally ignored by Git and not included in source
release packaging. Its `.tmp` suffix is an exclusion convention, **not permission
to clean it up**. Preserve it as permanent migration evidence; do not run broad
temporary-file cleanup over it. Original passwords/session tokens remain private.

| File | Bytes | SHA-256 | Read verification |
| --- | ---: | --- | --- |
| `govmatch-original.sqlite3` | 1,171,456 | `dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40` | Byte-identical to original before/after copying; immutable read, full integrity check and all nine table counts match |
| `govmatch-postgresql.dump` | 80,745 | `76cc8db021a443e9e7349ecf8b8df8553e93bef51a384700c2457d9334e109e6` | PostgreSQL 17.12 custom archive; pg_restore TOC read and complete SQL rendering succeed |
| `manifest.json` | See file | Records both checksums | Records source/target table counts, paths, sizes, timestamps and verification |

SQLite backup written at `2026-12-15T01:22:13.845555+05:30`; PostgreSQL backup
written at `2026-12-15T01:22:15.251092+05:30`. Credentials were supplied to pg_dump
through its child environment, never command arguments/logs. No credentials or
backup payloads are committed. All public PostgreSQL table counts remained equal
before and after the read-only dump. Archive reading/rendering is verified;
**an actual PostgreSQL restore rehearsal was not run**.

This is a database schema/data snapshot, not a cluster-wide/global-role backup.
The dump used `--no-owner --no-privileges`; an isolated restore must have its
approved ownership and SQL grants configured separately. Django's 64 permission
records and related application tables are included as ordinary database data.

The installed tools were located beside the running server:
`C:\Users\admin\PostgreSQL\17\pgsql\bin\pg_dump.exe` and `pg_restore.exe`.
They were not on PATH during Phase 9; no tool installation was needed.

## SQLite recovery

Do not restore over `govmatch.db`. Recalculate the backup SHA-256 and open it with
SQLite URI `mode=ro&immutable=1`, `PRAGMA query_only=ON` and `PRAGMA integrity_check`.
For a recovery rehearsal, copy the verified backup into a NEW destination filename
using exclusive creation, verify byte equality, and inspect it read-only. Keep
the original source and this backup unchanged. A future importer must explicitly
point at the approved source snapshot; changing its snapshot identity invalidates
the previous dry-run/ledger assumptions.

## PostgreSQL recovery

Never use DROP, TRUNCATE, recreate the target, `pg_restore --clean`, or restore
directly into the populated/current `govmatch_db`. These are prohibited.

For a separately authorized restore rehearsal, first establish a NEW absent
database name and a restricted isolated environment. A DBA may create that new
database without modifying an existing one. Use the matching PostgreSQL 17 client,
`pg_restore --no-owner --no-privileges --exit-on-error --single-transaction`
with the verified archive and explicit new host/port/database configuration.
No `--clean`/overwrite option is permitted. Supply secrets through a protected
passfile or process environment, never command lines/docs. Verify migration state,
constraints, all table counts and logical contents, with mail/ingestion/scheduling
disabled. Restore to a NEW private PDF location only; never replace originals.
This procedure is documentation, not a claim it was executed.

## Private archive verification and replay

Durable private directory:

`C:\Users\admin\Downloads\GovMatch\private-migration-data\dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40`

Manifest SHA-256:
`261283d94f9aa8f7b948602051b6464b93c1c803c4997cc26709d187ec8f6019`.
Created `2026-12-15T08:48:18.874014+00:00` (14:18:18 IST). Six files:
`archived.jsonl`, `context.jsonl`, `schema.json`, `pdfs.json`, `manifest.json`,
`manifest.sha256`. Directory/file access is limited to the current Windows operator
and SYSTEM; POSIX owners get 0700/0600. Do not publish, send, or place this archive
under a web/static/PDF directory. Its sanitized contents still contain private
candidate history and personal data. Git/release packaging excludes it.

Use the approved Python environment and explicit arguments from repository root:

```powershell
python manage.py migrate_legacy_sqlite --source govmatch.db --expected-source-sha256 dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40 --target-database govmatch_db --archive-root private-migration-data --verify-archive
python manage.py migrate_legacy_sqlite --source govmatch.db --expected-source-sha256 dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40 --target-database govmatch_db --archive-root private-migration-data --dry-run
```

Default mode is dry run. It writes no database/archive data. All PostgreSQL reads
use independent repeatable-read, read-only connections; target fingerprints are
compared before/after. A different configured database name is refused. Sensitive
values never enter command reports. There is **no --execute/active-import mode on this planning command**; the
separate approved command is described below.

`--archive-only` creates only the approved private bundle, not database records.
Replay of the same source snapshot verifies the existing bundle and leaves all
file hashes/mtimes unchanged. Source checksum mismatch, unsupported schema,
missing relationships, tampering or unapproved new conflicts stop processing.
Never delete/rewrite a failed bundle to make verification pass.

Writers use an exclusive `.archive.lock` with PID/time/source identity, private
staging, exclusive file creation, fsync and atomic directory rename. Windows
access/sharing failures get at most six rename attempts with 1.55 seconds total
backoff; a permanent denial preserves staging and never changes ACLs or overwrites
a committed bundle. A process
exception leaves any partial staging as evidence but releases its own lock. A
hard crash can leave a lock; never steal/automatically clear it. Check the recorded
PID, stop/confirm all archive workers, preserve staging/lock evidence and compare
with the approved source before a separately reviewed removal of a stale lock.
Do not delete an existing committed bundle. For a damaged bundle, preserve it and
rebuild from the verified source into a NEW approved parent directory named
`private-migration-data`; never overwrite forensic evidence.

The full sanitized context keeps every source parent identity; no candidate route
serves archive data. Original session credentials remain in protected evidence
only. Never revive FastAPI or make its SQLite session store active; archived
sessions are inactive and lack any token that Django could authenticate.

## Completed import and current recovery state

The ledger schema and 289-record import have now executed after explicit final
authorization from checkpoint `3ed9fb5`. All migration checks pass. The complete
run and 536 ledger entries reconcile 289 inserted, 246 archived and one Alembic
evidence row. No unrelated original record changed. See the final report and
`django-phase10-postimport-reconciliation.json` before any recovery decision.

A new private backup was taken before applying the ledger schema:
`.phase10-import-backups-20261215T163003-a72da324.tmp/before-ledger-postgresql.dump`.
SHA-256: `69fb6ec6c2b76dd79488f4ea2d1b21d62fa256c1828843ede4ee5210cdd01bf6`.
The adjacent manifest records the original row digests and target snapshot. Its
private ACLs are verified. The original two backups remain unchanged; none of
these permanent evidence directories may be swept by temporary-file cleanup.

The completed import mapping checksum is
`d688fb95042f5531f2c07316c1539b34772d93d30dc4f5d11888f09d44281389`.
The final dataset fingerprint is
`78c13e9653ff31b4c7e855152bddf9c22d31b3b08c297e736033075d61ab4041`.
Later legitimate candidate/admin changes can alter the dataset fingerprint; that
is not permission to overwrite them from the old source. Preserve them and audit
ledger relationships independently.

For read-only source/ledger planning, use `migrate_legacy_sqlite` with the existing
explicit source/target/archive arguments and `--dry-run --prepare-import`, plus
`--expected-archive-manifest-sha256 261283d94f9aa8f7b948602051b6464b93c1c803c4997cc26709d187ec8f6019`.
The source SHA is
`dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40`.
The typed post-import plan identifies 289 already-imported mappings and zero new
inserts. Its outer legacy archive-only counts are historical proposal counts;
use `import_preparation` and the actual ledger to distinguish reused-imported from
new inserts. Verify archive membership and checksums without recreating it.

The separate command `import_approved_legacy` performed the one approved attempt.
It requires the exact checkpoint, source/archive/policy/target fence, applied
schema, pinned full plan and target SHA, 289 new inserts and zero reuses/conflicts.
It now refuses a second import because no new inserts remain. Do not bypass the
fence, delete ledger rows or retry blindly. A successful commit followed by a lost
client response must be reconciled read-only against the complete ledger before
any further action. Synthetic tests exercise atomic interruption/retry and safe
completed replay, but no real-source replay was performed.

A failure before commit rolls database rows back. File copies are not transactional:
verified unreferenced private files can remain for inspected recovery and byte-
identical reuse. Conflicting copies must never be overwritten. Preserve partial
staging, source files and any lock evidence. No such failure occurred in this run.
PostgreSQL sequence values may leave harmless gaps after rollback and never move
backward. No automatic database delete/rollback/DROP/TRUNCATE is provided.

Any future rollback requires a new explicitly approved ledger-based plan and a
fresh backup of the current populated target. The older backups predate the import;
restoring them over the target would discard imported and later user data. Do not
restore them in place. Production restore rehearsal requires a separately approved
new isolated database. Existing permissions, unrelated records and post-import
edits must be retained. Never recalculate eligibility or reset real passwords to
force reconciliation. Publication and administrative provisioning remain separate.

The actual source, private archive, original backups and all 100 protected artifacts
are unchanged. All 31 copied PDFs match originals and validate safely. Source reads
are batched at 200 rows, with a 100,000-row source and per-target-table planning cap;
larger datasets require an explicitly reviewed strategy.
