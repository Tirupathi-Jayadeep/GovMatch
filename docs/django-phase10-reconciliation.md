# Phase 10 final source-to-target reconciliation

15 December 2026, Asia/Calcutta. Final execution explicitly authorized and completed: **289 actual inserts; 246 private archive records; zero reuses/exclusions**. The current actual result is [django-phase10-postimport-reconciliation.json](django-phase10-postimport-reconciliation.json); the preparation evidence is [django-phase10-preparation-dry-run.json](django-phase10-preparation-dry-run.json); [django-phase10-dry-run.json](django-phase10-dry-run.json) preserves the previous archival checkpoint. Source snapshot and both backups remain unchanged.

## Disposition accounting

| Source table | Source | Privately archived | Final proposed inserts | Actual inserted | Reused | Excluded records | Evidence only |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| users | 2 | 0 | 2 | 2 | 0 | 0 | 0 |
| user_sessions | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| profiles | 2 | 1 | 1 | 1 | 0 | 0 | 0 |
| sources | 8 | 0 | 8 | 8 | 0 | 0 | 0 |
| notifications | 66 | 2 | 64 | 64 | 0 | 0 | 0 |
| posts | 141 | 34 | 107 | 107 | 0 | 0 | 0 |
| eligibility_results | 282 | 175 | 107 | 107 | 0 | 0 | 0 |
| alerts | 28 | 28 | 0 | 0 | 0 | 0 | 0 |
| alembic_version | 1 | 0 | 0 | 0 | 0 | 0 | 1 |

**Domain totals: 535 = 246 privately archived + 289 actually inserted.** Reuses
and record exclusions are zero. The Alembic row is separate preserved evidence.
Every source identity has one disposition; overlapping archival reasons do not
double-count records. The ledger has 536 entries: 289 inserted, 246 archived and
one evidence row. All actual payloads and parent mappings match the typed source.
No duplicate logical record, orphan, lost dependent or unresolved conflict remains.

The archive contains 246 disposition records plus a **536-node sanitized source context** (535 domain rows plus Alembic evidence). Context copies are relationship evidence, not additional migrated/archived entities. All parent references resolve within that context, with archive/proposed-active status explicitly recorded. No dangling relation or duplicate source profile/post pair was found.

## Approved conflicts and dependencies

- All 28 alerts remain unowned in the private archive, with exact IDs/content/timestamps and original foreign keys. None becomes a candidate alert.
- Profile 1 remains unassigned, with all 141 evaluations and both Applied records (result IDs 1 and 6) privately preserved. No owner was inferred.
- Notifications 17 and 18, their two posts and all four dependent evaluations are archived. Original invalid URLs and validation reason codes are preserved; overlapping unowned history is counted once.
- All 32 reversed-age posts retain the original limits. All 64 dependent evaluations are archived. No limit was swapped and no historical verdict/reason/clause/hash was recalculated.
- The union of archived evaluations is **175**: 141 unowned-profile records, plus 32 owned-profile reversed-age records and two owned-profile invalid-notification records. The other **107** owned-profile evaluations were actually inserted.
- All six sessions exist only as inactive historical archive entries. Original activity is recorded as transformation metadata. Token values are absent; no Django UserSession/django_session was created. Source originals remain untouched and usable only as protected evidence, never as an active auth store.

## Sensitive fields and access

Session tokens, password hashes and OTP/reset-token values are intentionally omitted from archive/context payloads and listed in `redacted_fields`. Record exclusion count is zero; field redaction is a separate explicit security treatment. Original sensitive values remain in the protected SQLite and verified backup. Do not treat sanitized context as a replacement authentication source.

Archive: `private-migration-data/dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40`. Windows ACLs allow only the current operator and SYSTEM; POSIX uses owner-only directories/files. No candidate/admin web route serves it. Packaging rejects this directory name even when nested or case-varied. Read-only verification reconstructs sanitized records/relationships from the immutable source and checks all file SHA-256 values and the pinned manifest hash.

Manifest SHA-256: `261283d94f9aa8f7b948602051b6464b93c1c803c4997cc26709d187ec8f6019`. Archived at `2026-12-15T08:48:18.874014+00:00` (UTC). Idempotent replay preserved all six archive file hashes and modification times. No existing bundle is overwritten; partial staging/locks require documented operator review.

## PostgreSQL final state

The reviewed ledger migration and actual import are complete. The 22 public
tables contain 289 domain records, one complete run and 536 ledger entries.
Django infrastructure has 72 permission definitions, 18 content types and 31
migration entries; no user received administrative grants. Every pre-existing
row is unchanged. Final snapshot SHA-256:
`78c13e9653ff31b4c7e855152bddf9c22d31b3b08c297e736033075d61ab4041`.
There are zero unresolved source, graph, disposition or target-payload conflicts.
Real-password login and production restore remain untested; no real password
change or restoration is authorized or claimed.

## PDF reconciliation

All 31 original files and references passed source membership, SHA-256 and Django PDF-content validation. All 31 private copies now match the originals byte-for-byte at the snapshot-qualified target references. Originals were not moved or changed. Thirty-five source notifications have no PDF reference. The source mapping remains:

| Notification source ID | Original relative path | SHA-256 |
| ---: | --- | --- |
| 23 | `data/pdfs/ibps/notification_23.pdf` | `febbb6f40c9bc59728321a5587429962c23f787cebe74d40012503c607bc0a01` |
| 24 | `data/pdfs/ibps/notification_24.pdf` | `ed5ed998e2f849cebd29596814e77ce913f6c6659d1581e710c0eefbd771ae9f` |
| 25 | `data/pdfs/ibps/notification_25.pdf` | `39c3932b2014fa728a88ec46e0a39235e6dd3aa18717f1af97cf24725e629966` |
| 26 | `data/pdfs/ibps/notification_26.pdf` | `86e92e11380ec4e1a478eb110e2207eeba61e761ab138d56e5f75c6ccd1f8b3a` |
| 27 | `data/pdfs/ibps/notification_27.pdf` | `667a95d9f0e91b9a2698a5d74744b2522a055f245121cbce53772ecd96020516` |
| 28 | `data/pdfs/ibps/notification_28.pdf` | `89211d508627cb82cab4bdae82ff70f4a1c9dc2a7a4db677f8c80782e4aabbf8` |
| 29 | `data/pdfs/ibps/notification_29.pdf` | `dd77db3b6d07e1ad1ced6e140b10e1577015ae59cf7f4c1e23dd656bc24f731a` |
| 30 | `data/pdfs/ibps/notification_30.pdf` | `9a29b3d6f43fb9ec67e76a830242f179cb15aa4f88de69bcbbf44cb621e4dbb8` |
| 31 | `data/pdfs/ibps/notification_31.pdf` | `ae98e1b38b87281940c6ecdfad643f5c73d2656ad7881751253e8730247e269e` |
| 33 | `data/pdfs/ibps/notification_33.pdf` | `ebbbffb1b0b04e74ecf2e57b1b8e92e1b3d3f1ba65d1f57d87c84c9a4a08ef92` |
| 34 | `data/pdfs/ibps/notification_34.pdf` | `60138292261c299c06c324d8a8dc99056de38d36922f347eb3ce32e31cb55d27` |
| 35 | `data/pdfs/ibps/notification_35.pdf` | `b8da28e01e2e43704eea9e68cf6287b0c46e2a83857061fa314c5f8accb3eccb` |
| 38 | `data/pdfs/ibps/notification_38.pdf` | `c1c8ba76d8a6c121e6ca1282093c185a912c96552c4dbdbb8db6ceacc0d3dffc` |
| 39 | `data/pdfs/ibps/notification_39.pdf` | `c6de320421b1e9c37bd5696d9892541e6f6f675173f0e3981ebae77d7de9df94` |
| 40 | `data/pdfs/ibps/notification_40.pdf` | `351dd5778d4e4118b5a4857b28e4ad101150319f1f08c7832213547a2e5470ee` |
| 41 | `data/pdfs/ibps/notification_41.pdf` | `0463c9873f503206f156ebd97fc44b891905fb00e368359d1b62d16219c3c939` |
| 43 | `data/pdfs/ibps/notification_43.pdf` | `8caf70362dc8b578a60db7177a227352c30c8ae097b62bbf7ba20a639c0437f5` |
| 44 | `data/pdfs/ibps/notification_44.pdf` | `7c52dbe0911f573306f37ed134ae7a49d0cb89701824bff75946f210bae85817` |
| 45 | `data/pdfs/ibps/notification_45.pdf` | `001bc15c1b51e4aea1f9590bd3a7e9b306da4d28c2ece61c0568070b9803d7e4` |
| 46 | `data/pdfs/ibps/notification_46.pdf` | `d0502c860ec3135638de9c798f08b44a8cf3dec097394d0fd047acbbb750306e` |
| 47 | `data/pdfs/ibps/notification_47.pdf` | `16d25cd04e86f1e827a606b42c041f29ef642c469a8ef3103df0d498832d5829` |
| 48 | `data/pdfs/ibps/notification_48.pdf` | `1c10773a0e692e0bfd7e0565724420ed4d05756420a88eb5805c684876c0f084` |
| 51 | `data/pdfs/ibps/notification_51.pdf` | `71079dc30427a47559fde618926c12eae83880515dd94f7c12bc031f8222483c` |
| 54 | `data/pdfs/ibps/notification_54.pdf` | `b46d9a34358a3594f9b5f88fcfc4a19da872be11f9ec587f56e570e0b8845a67` |
| 56 | `data/pdfs/ibps/notification_56.pdf` | `2854c95824052a7418f6f51cda35c3fb30440c4193d2836b09346d96b9aa968c` |
| 57 | `data/pdfs/ibps/notification_57.pdf` | `581dc7bb71a19685fe76febd3acbb0914539fef7ab4a6d3dc6fedb00245c08c0` |
| 58 | `data/pdfs/ibps/notification_58.pdf` | `cd274dc613c4905be2de27b4ea2c695b1b5bbc1e6347e32a3765874fcc572a44` |
| 59 | `data/pdfs/ibps/notification_59.pdf` | `29140d9f0b6112cffece6e831453bfcecc4688f9569b620580fc16950d83af33` |
| 60 | `data/pdfs/ibps/notification_60.pdf` | `311671ee11ff516e780d21934b8347fcf4b63a4e8ed9f752887d63a6afa0fea8` |
| 65 | `data/pdfs/ibps/notification_65.pdf` | `0e73a30affb383c931212f3b54bcb26c76cad18d3609e8d1a3604a44cbd0e1a8` |
| 66 | `data/pdfs/ibps/notification_66.pdf` | `fdb58f309caad4a3a97db090964ea11cbcf0d23ad3f3a4687e526c53043b848a` |


## Actual final reconciliation

The reviewed ledger schema and 289-record import have now executed under explicit
final authorization. Earlier JSON preparation reports preserve zero-import checkpoint context;
the execution and post-import reports record the current application state. The final fingerprint is
`78c13e9653ff31b4c7e855152bddf9c22d31b3b08c297e736033075d61ab4041`.
All original PostgreSQL rows remain unchanged. The ledger SHA-256 is
`d688fb95042f5531f2c07316c1539b34772d93d30dc4f5d11888f09d44281389`.

All 64 notifications remain pending, eight sources disabled, two users without
staff/superuser/group/explicit permission grants, and zero alerts/sessions. Profile
2/User 2 and all 107 evaluations retain ownership; all 107 active historical
statuses are source `pending`. Both Applied records remain in Profile 1's private
archive. All 31 copied PDFs are byte-identical and safe, with valid references.
All 246 archive records and six archive-file hashes/mtimes are unchanged. The
original two backups and fresh pre-ledger backup verify, as do all 100 protected
artifacts. Password salt/digest equality is checked without a real login/reset.

Actual-user read-only view checks show only their owned profile/history and no
pending recruitment visibility. Real HTTP requests confirm empty public listing,
404 for pending details/PDFs and private archive, and admin login protection.
No real email, scheduling, publication or historical reevaluation occurred.
