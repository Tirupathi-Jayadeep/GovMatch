# Phase 10 final import and reconciliation report

15 December 2026, Asia/Calcutta. Explicit final authorization starts at
`3ed9fb5fd3ae506a5bd11d413337c24c798463de` on `django-migration`.
**The authorized import committed successfully on its first attempt: 289 inserted,
zero reused. All 246 privately archived records remain outside active tables.**

## Execution evidence

- [Ledger schema execution](django-phase10-schema-execution.json): only
  `recruitment.0003_legacyimportrun_legacyimportrecord` applied. No database reset,
  DROP, TRUNCATE or recreation. Every original PostgreSQL row was preserved.
  Normal Django post-migration metadata added two content types, eight permission
  definitions and one migration entry. No user received those permissions.
- [Final complete pre-import dry-run](django-phase10-final-preimport-dry-run.json):
  exactly 289 inserts, zero conflicts/reuses, all 289 source-to-target mappings
  identical to the approved preparation checkpoint, valid parents and 31 PDFs.
  Archive, original backups, fresh backup and 100 protected artifacts verified
  immediately beforehand. The target fingerprint changed only as expected for
  the approved ledger schema.
- [Actual execution](django-phase10-import-execution.json): one atomic transaction,
  289 inserts, 31 new byte-verified private PDF copies, zero reused records/files.
  There was no execution failure, rollback, retry or real-source test import.
- [Post-import reconciliation](django-phase10-postimport-reconciliation.json):
  exhaustive source/payload/ledger/relationship checks, performed read-only.
  All 289 stored payloads match their typed source mappings exactly.
- [Running-server verification](django-phase10-http-verification.json): real HTTP
  GET requests against the Django server at `127.0.0.1:8010`; pending recruitment
  is absent from public listings, direct detail/PDF requests return 404, private
  archive paths return 404, and anonymous admin access redirects to login.

## Actual source-to-target accounting

| Source table | Source | Privately archived | Actually inserted | Reused | Excluded records |
| --- | ---: | ---: | ---: | ---: | ---: |
| users | 2 | 0 | 2 | 0 | 0 |
| user_sessions | 6 | 6 | 0 | 0 | 0 |
| profiles | 2 | 1 | 1 | 0 | 0 |
| sources | 8 | 0 | 8 | 0 | 0 |
| notifications | 66 | 2 | 64 | 0 | 0 |
| posts | 141 | 34 | 107 | 0 | 0 |
| eligibility_results | 282 | 175 | 107 | 0 | 0 |
| alerts | 28 | 28 | 0 | 0 | 0 |
| Domain total | **535** | **246** | **289** | **0** | **0** |

**535 = 289 actually imported + 246 privately archived.** Every domain source ID
has exactly one ledger disposition. The additional Alembic row is evidence only;
there are 536 unique ledger entries and one complete import run. The archive's
536-node context is relationship evidence, not additional migrated records.
No duplicate logical record, orphan dependency or unresolved conflict was found.
All source-parent IDs map to the expected target parents. Every pre-existing
PostgreSQL row remains present and unchanged.

Profile 2 remains owned by User 2; all 107 imported evaluations retain that owner
and their original posts. Their original status is `pending` (107), not fabricated
Saved/Applied history. Archived Profile 1 retains all 141 evaluations, including
both Applied records (IDs 1 and 6). Invalid Notifications 17/18 and their dependent
posts/history, all reversed-age posts/history and all 28 unowned alerts remain
private. Overlapping archival reasons are counted once. No ownership was guessed,
no age range swapped and no historical eligibility result recalculated.

## Password, permissions, publication and PDFs

The original PBKDF2-HMAC-SHA256 encoding uses 600,000 iterations and a binary
hex-decoded salt. A bounded `gmlegacy$` wrapper preserves the original salt and
digest in a 127-character Django password value. Both actual imported password
values equal this exact wrapper of the original source encoding. No reset,
plaintext password login, digest regeneration or real credential upgrade occurred.
Neither account is identified as requiring reset. Controlled tests prove agreement
with frozen original hash functions, wrong-password rejection, Unicode support
and Django's normal preferred-hasher upgrade only on successful authentication.
Real migrated-account password authentication remains untested because plaintext
passwords are unknown and real password changes were prohibited.

The historical role field is retained (including the original admin label), but
both accounts have `is_staff=False`, `is_superuser=False`, zero groups and zero
explicit permissions. Neither has Django Admin or recruitment management access;
the legacy role-only authorization-check endpoint remains an informational role
check. No administrative record-management permission was granted.

All 64 notifications are **pending administrative review**, all eight sources are
disabled for ingestion, and there are zero active alerts or usable legacy sessions.
The six old sessions remain inactive, token-free historical metadata in the archive;
no token was copied to Django's session stores. Actual owner-scoped read-only view
checks isolate the migrated profile/history, and both migrated users and anonymous
users see zero pending notifications. No archive record is published or activated.

All original official/application URLs validate without substitution. All 31 private
PDF copies are byte-identical to the originals, safely parsed, and referenced under
snapshot-qualified private relative paths. Originals were not moved or modified.
Public PDF/detail routes reject pending notifications. No real email, crawl,
scheduling job, match evaluation or automatic publication ran.

## Audited executor and recovery

The approved command is `import_approved_legacy`; it uses the already audited
transactional executor, with a narrow checkpoint/source/archive/policy/target/count
fence. The complete dry-run summary and target fingerprint are pinned by SHA-256.
Only the exact authorized 289-record snapshot can dispatch. The synthetic test
entry point still rejects the real source unconditionally. The original
`migrate_legacy_sqlite` command remains a planner/archive verifier.

The execution core retains atomic database transactions, source advisory locks,
domain-table locks, dependency ordering, explicit identity mapping, insert-only
writes, unchanged-target validation, per-record failure codes and the unique
source-ID ledger. An aggregate SHA-256 verifies ledger mappings. Completed ledger
replay is tested with synthetic fixtures; the one-shot real import command now
rejects a second import because zero new inserts are proposed. This rejection was
verified read-only, without executing the importer again.

Filesystem copies are not database-transactional. A failed future attempt could
leave verified unreferenced private files for inspected recovery/reuse; no such
recovery was needed here. No blind retry or destructive automatic rollback is
provided. PostgreSQL sequences advance without decreasing; rollback can leave
normal gaps. See [recovery guide](django-phase10-recovery-guide.md) and
[executor audit](django-phase10-executor-audit.md).

## Actual post-import validation

Runtime: Django 5.2.20, Python 3.13, local PostgreSQL 17.12, using
`.phase9-env.tmp/Scripts/python.exe`. Full tests write only controlled fixtures to
fresh retained verification databases; no real source data is used as a fixture.

- Full PostgreSQL suite: **259 run, 258 passed, one skipped**, 225.127s; direct Python process exit code 0.
  The first post-import run also passed (235.031s). The repeat captured the
  Python exit directly after PowerShell stderr redirection made its wrapper
  status ambiguous. The existing Windows real-symlink test is skipped. Database
  `govmatch_verify_1e45cf2c6fbd43e9964b1c61abe7ad12` is retained; no DROP/TRUNCATE.
- Focused compatibility/executor/authorization suite: **23 passed** (85.088s).
- Retained pytest suite: **42 passed** (7.96s), including retained extraction
  contracts. The first sandboxed run had 40 passes and two Windows temp-directory
  fixture setup errors; rerunning with required filesystem access passed unchanged.
- Eligibility differential parity: **1,271 comparisons, zero mismatches**
  (744 golden, 527 supplemental). Golden extraction benchmark: nine fields,
  precision/recall/F1 all 100%. Django ingestion extraction parity is in the full
  PostgreSQL suite. No rules, oracle, golden expectations or references changed.
- `manage.py check`: zero issues. `makemigrations --check --dry-run`: no changes.
  `migrate --check`: passes, unlike the deliberately pending preparation checkpoint.
- Ruff across maintained Django code and retained verification/build scripts: passed.
- Protected evidence: **100 verified**, none unavailable; 31 source PDFs unchanged.
- Release build/inspection: **253 members**, including the approved command
  and final evidence. Private source/copied PDFs, database, archive, backups and
  credentials are excluded. Independent ZIP membership/content checks pass.
- HTTP verification and read-only actual-user authorization checks passed. No real
  user was signed in and no real email was sent. No remote CI ran (no Git remote).

## Integrity and backups

Source SQLite and its original backup SHA-256 remain:
`dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40`.
Original PostgreSQL backup SHA-256 remains:
`76cc8db021a443e9e7349ecf8b8df8553e93bef51a384700c2457d9334e109e6`.
Both remain untouched under `.phase10-backups-20261215T012213-65b95ef4.tmp`.

A new private pre-ledger PostgreSQL backup was created at
`.phase10-import-backups-20261215T163003-a72da324.tmp/before-ledger-postgresql.dump`,
SHA-256 `69fb6ec6c2b76dd79488f4ea2d1b21d62fa256c1828843ede4ee5210cdd01bf6`.
These `.tmp` backup directories are permanent recovery evidence, not cleanup files.
Private ACL verification passed. A production restore rehearsal was not performed.

Private archive manifest SHA-256 remains
`261283d94f9aa8f7b948602051b6464b93c1c803c4997cc26709d187ec8f6019`.
All six archive files retain their checksums and modification times, with original
archival timestamp `2026-12-15T08:48:18.874014+00:00`. All relationships and 246
archive dispositions verify. Sanitized archives deliberately omit sensitive
credentials; unchanged source/backups preserve original evidence. This is a
complete record reconciliation, not a claim of identical active schemas or of
preserving intentionally excluded credentials inside the sanitized archive.

Final target dataset fingerprint:
`78c13e9653ff31b4c7e855152bddf9c22d31b3b08c297e736033075d61ab4041`.
Ledger mapping checksum:
`d688fb95042f5531f2c07316c1539b34772d93d30dc4f5d11888f09d44281389`.
There are 22 public tables, 72 permission definitions, 18 content types, 31 schema
migration entries, one import run and 536 ledger entries. Those infrastructure
rows are not extra source-domain records.

## Remaining limitations and Git

No unresolved migration conflict remains. Notifications await authorized human
review; no administrative user was provisioned by this import. Real-password
login, live SMTP/OAuth/TLS, production restore and deployment readiness remain
outside the verified scope. Historical evaluation fingerprints/check arrays that
did not exist in the source remain explicitly unknown; no results were recomputed.
Planning caps at 100,000 source rows and 100,000 rows per target table.

Historical audit/preparation JSON reports remain unchanged as evidence of their
then-zero imported records and gates; the new execution/reconciliation reports
above are the actual final state. `main` remains
`52947557caac1256128984199064bfc3b371b9e9`. Final delivery records the final commit
on `django-migration` and clean working tree. No subsequent phase is started.
