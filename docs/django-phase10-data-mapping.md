# Phase 10 field mapping - actual import and preserved private archive

This inventory follows the actual SQLite schema, not SQLModel declarations alone. Every source column is accounted for. The approved archive is preserved unchanged and the final authorized ledger migration/import have executed. Exactly 289 records were inserted and 246 remain privately archived. See `django-phase10-postimport-reconciliation.json`; earlier dry-run reports remain historical evidence.

## Approved disposition layer (overrides normal-model inventory below)

| Source population | Actual private archive | Actually imported |
| --- | ---: | ---: |
| users | 0 (sanitized context only) | 2 |
| user_sessions | 6, inactive historical metadata only | 0 |
| profiles | 1 (ID 1, unassigned) | 1 (ID 2) |
| sources | 0 (context only) | 8 |
| notifications | 2 (IDs 17,18) | 64 |
| posts | 34 (32 reversed ages plus two invalid-notification children) | 107 |
| eligibility_results | 175 unique dependent records | 107 |
| alerts | 28, all NULL owners retained | 0 |
| alembic_version | 1 context evidence row, not an archival conflict | 0 |

Archive storage is separate from all Django models. `context.jsonl` preserves a sanitized 536-node relationship graph; `archived.jsonl` contains the 246 uniquely archived domain records, with source table/ID, reason codes, original fields/relationships and an aware archival timestamp. Context replicas are not additional dispositions. Original IDs/NULL owners stay unchanged.

All six session `is_active` values become false only in the archive; original activity is retained in transformation metadata. `session_token` values are omitted, never hashed into a potentially reusable Django credential. User password hashes, OTP codes and reset tokens are also omitted from context. `redacted_fields` explicitly identifies these fields. Original sensitive values remain only in protected SQLite/backups; none is discarded from those originals.

The normal-model field/type inventory below remains a reference for the proposed import; it does **not** mean that archived sessions/alerts/profile/history will be inserted into those models. No existing Django validation is weakened to accept invalid source criteria or URLs.

## Global conversion and matching policy

- Preserve original IDs when free, otherwise use an explicit table/source-ID/target-ID ledger. A primary-key match alone never establishes logical identity.
- Integer/Boolean values must validate against target types; dates remain dates; timestamp offsets are preserved/normalized to UTC. Interpret naive timestamps as UTC only where the archived producer establishes that meaning; otherwise stop for a timezone decision.
- Preserve NULL where supported; do not conflate NULL, zero and empty strings. Document every required nullable-to-default conversion. Check string lengths and finite numeric values; never truncate.
- Foreign keys resolve through mapped parent identities, never through coincidental target IDs. Import parents before children. Ambiguous matching, missing parents, unknown columns or changed target rows stop the whole write plan.
- Domain tables currently have no records. Nevertheless, recheck existing target users by normalized email/Google identity, sources by validated publisher identity, notifications by publisher plus full document/version evidence, posts by parent plus complete criteria identity, and evaluations by mapped profile/post. Reuse only an unambiguous equivalent record; differing passwords, ownership, history or application state are conflicts, not overwrite permission.
- Alerts require verified owner/event identity. Preserve distinct historical events; never deduplicate only by post/type. Interrupted replays must use source snapshot identity and a committed ledger, not guesses from primary keys.
- Preserve target Saved/Applied fields, first timestamps, notes and references if later target data exists. Historical evaluation fields are copied, never recalculated. Conflicting current/history records need a separate preservation decision.

## All source columns

### Per-table relationships and constraints

| Table | Actual SQLite constraints | Django constraints / migration consequences |
| --- | --- | --- |
| users | PK; unique email index; Google subject index is not unique | Unique PK/email/username, partial uniqueness for nonempty Google subject; detect normalized identity conflicts; never escalate superuser privileges |
| user_sessions | PK; user/token indexes, but no actual FK or unique-token constraint | Required User FK and unique token; check parent mapping and safe inactive token transformation, not active session replay |
| profiles | PK, nullable User FK | Nullable User FK; user/active index, no unique profile-per-user rule; profile 1 must not be adopted |
| sources | PK and unique publisher name | Unique name and nullable unique code; official URL validation remains enforced |
| notifications | PK and nullable Source FK; URL is not unique | Nullable Source FK, nullable unique ingestion key and nullable revision link; preserve distinct document versions, no URL-only deduplication |
| posts | PK and required Notification FK | Required Notification FK; no uniqueness by post name; preserve distinct roles/criteria and enforce numeric validation |
| eligibility_results | Actual schema has PK only, despite SQLModel's declared pair constraint/FKs | Required Profile/Post FKs, unique profile/post pair and valid tracking-status check; source duplicate/orphan queries passed; do not replace existing target application history |
| alerts | PK and nullable User/Notification/Post FKs | Required User FK, nullable Notification/Post FKs and nullable unique event key; source owner NULLs block normal import |
| alembic_version | PK version_num | Evidence only; never manufacture a Django migration from an Alembic identifier |

Constraint checks and identity matching must be rerun transactionally before
writes; this documentation does not create, drop or alter any constraint.

### users -> accounts.User

| Source column | SQLite type / nullable | Target field / type / nullable | Treatment |
| --- | --- | --- | --- |
| `id` | INTEGER; NULL no | `id` / BigAutoField; NULL no | Preserve if available; explicit old-to-new ledger if changed. Never use PK alone for idempotency. |
| `email` | VARCHAR(255); NULL no | `email` / CharField(255); NULL no | Trim/lowercase using existing account normalization; detect collisions before matching; never replace an existing account password/identity. |
| `full_name` | VARCHAR(200); NULL yes | `full_name` / CharField(200); NULL no | Source NULL becomes empty string only because Django field is nonnullable; record the transformation. |
| `picture_url` | VARCHAR(500); NULL yes | `picture_url` / CharField(500); NULL yes | Preserve value after type/null/length validation. |
| `google_sub` | VARCHAR(100); NULL yes | `google_sub` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `created_at` | DATETIME; NULL no | `date_joined` / DateTimeField; NULL no | Rename only; preserve timestamp using verified legacy timezone semantics. |
| `last_login` | DATETIME; NULL no | `last_login` / DateTimeField; NULL yes | Preserve value after type/null/length validation. |
| `hashed_password` | VARCHAR(255); NULL yes | `password` / CharField(128); NULL no | Validated binary-salt legacy format wrapped with gmlegacy$ (127 characters), preserving original salt/digest. Controlled Django authentication and upgrade pass; no real password reset or plaintext login attempted. |
| `role` | VARCHAR(50); NULL yes | `role` / CharField(50); NULL no | Preserve role string. No inferred superuser privileges; staff/model permissions need explicit mapping. |
| `is_verified` | BOOLEAN; NULL yes | `is_verified` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `two_factor_enabled` | BOOLEAN; NULL yes | `two_factor_enabled` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `otp_code` | VARCHAR(10); NULL yes | `otp_code` / CharField(128); NULL yes | Explicit temporary-proof invalidation policy; no populated OTP/reset secrets in this snapshot. Retain source evidence privately; do not enable a stale challenge. |
| `otp_expires_at` | DATETIME; NULL yes | `otp_expires_at` / DateTimeField; NULL yes | Explicit temporary-proof invalidation policy; no populated OTP/reset secrets in this snapshot. Retain source evidence privately; do not enable a stale challenge. |
| `otp_attempts` | INTEGER; NULL yes | `otp_attempts` / IntegerField; NULL no | Explicit temporary-proof invalidation policy; no populated OTP/reset secrets in this snapshot. Retain source evidence privately; do not enable a stale challenge. |
| `reset_token` | VARCHAR(100); NULL yes | `reset_token` / CharField(128); NULL yes | Explicit temporary-proof invalidation policy; no populated OTP/reset secrets in this snapshot. Retain source evidence privately; do not enable a stale challenge. |
| `reset_token_expires_at` | DATETIME; NULL yes | `reset_token_expires_at` / DateTimeField; NULL yes | Explicit temporary-proof invalidation policy; no populated OTP/reset secrets in this snapshot. Retain source evidence privately; do not enable a stale challenge. |
| `notification_pref_new_jobs` | BOOLEAN; NULL yes | `notification_pref_new_jobs` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `notification_pref_deadlines` | VARCHAR(20); NULL yes | `notification_pref_deadlines` / CharField(20); NULL no | Preserve value after type/null/length validation. |
| `notification_pref_profile_updates` | BOOLEAN; NULL yes | `notification_pref_profile_updates` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `notification_pref_email` | BOOLEAN; NULL yes | `notification_pref_email` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `otp_purpose` | VARCHAR(50); NULL yes | `otp_purpose` / CharField(50); NULL yes | Explicit temporary-proof invalidation policy; no populated OTP/reset secrets in this snapshot. Retain source evidence privately; do not enable a stale challenge. |
| `otp_last_sent_at` | DATETIME; NULL yes | `otp_last_sent_at` / DateTimeField; NULL yes | Explicit temporary-proof invalidation policy; no populated OTP/reset secrets in this snapshot. Retain source evidence privately; do not enable a stale challenge. |

### user_sessions -> accounts.UserSession

| Source column | SQLite type / nullable | Target field / type / nullable | Treatment |
| --- | --- | --- | --- |
| `id` | INTEGER; NULL no | `id` / BigAutoField; NULL no | Preserve if available; explicit old-to-new ledger if changed. Never use PK alone for idempotency. |
| `user_id` | INTEGER; NULL no | `user_id` / ForeignKey; NULL no | Resolve accounts.User through the parent mapping; preserve NULL only if permitted. |
| `session_token` | VARCHAR(100); NULL no | `session_token` / CharField(100); NULL no | APPROVED: omit token values from private archive/context; preserve inactive metadata and original credentials only in protected source/backups. Never insert these sessions into active Django auth tables. |
| `device` | VARCHAR(100); NULL no | `device` / CharField(100); NULL no | Preserve value after type/null/length validation. |
| `browser` | VARCHAR(100); NULL no | `browser` / CharField(100); NULL no | Preserve value after type/null/length validation. |
| `last_active` | DATETIME; NULL no | `last_active` / DateTimeField; NULL no | Preserve value after type/null/length validation. |
| `is_active` | BOOLEAN; NULL no | `is_active` / BooleanField; NULL no | APPROVED and executed: False in all six archived session records; source activity retained in transformation metadata. Original SQLite untouched. |
| `expires_at` | DATETIME; NULL yes | `expires_at` / DateTimeField; NULL yes | Preserve value after type/null/length validation. |

### profiles -> accounts.Profile

| Source column | SQLite type / nullable | Target field / type / nullable | Treatment |
| --- | --- | --- | --- |
| `id` | INTEGER; NULL no | `id` / BigAutoField; NULL no | Preserve if available; explicit old-to-new ledger if changed. Never use PK alone for idempotency. |
| `dob` | DATE; NULL no | `dob` / DateField; NULL no | Preserve value after type/null/length validation. |
| `gender` | VARCHAR(20); NULL yes | `gender` / CharField(20); NULL yes | Preserve value after type/null/length validation. |
| `category` | VARCHAR(10); NULL yes | `category` / CharField(20); NULL yes | Preserve value after type/null/length validation. |
| `pwd` | BOOLEAN; NULL no | `pwd` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `ex_serviceman` | BOOLEAN; NULL no | `ex_serviceman` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `state` | VARCHAR(50); NULL yes | `state` / CharField(50); NULL yes | Preserve value after type/null/length validation. |
| `education_level` | VARCHAR(30); NULL yes | `education_level` / CharField(30); NULL yes | Preserve value after type/null/length validation. |
| `degree` | VARCHAR(100); NULL yes | `degree` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `branch` | VARCHAR(100); NULL yes | `branch` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `specialization` | VARCHAR(200); NULL yes | `specialization` / CharField(200); NULL yes | Preserve value after type/null/length validation. |
| `percentage` | FLOAT; NULL yes | `percentage` / FloatField; NULL yes | Preserve value after type/null/length validation. |
| `cgpa` | FLOAT; NULL yes | `cgpa` / FloatField; NULL yes | Preserve value after type/null/length validation. |
| `experience` | VARCHAR(50); NULL yes | `experience` / CharField(50); NULL yes | Preserve value after type/null/length validation. |
| `preferred_sectors` | VARCHAR; NULL yes | `preferred_sectors` / TextField; NULL yes | Preserve value after type/null/length validation. |
| `profile_name` | VARCHAR(100); NULL yes | `profile_name` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `full_name` | VARCHAR(100); NULL yes | `full_name` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `is_active` | BOOLEAN; NULL yes | `is_active` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `user_id` | INTEGER; NULL yes | `user_id` / ForeignKey; NULL yes | Nullable in both schemas. Profile 1 stays NULL unless evidence-backed ownership is supplied; never adopt it for a candidate. |

### sources -> recruitment.Source

| Source column | SQLite type / nullable | Target field / type / nullable | Treatment |
| --- | --- | --- | --- |
| `id` | INTEGER; NULL no | `id` / BigAutoField; NULL no | Preserve if available; explicit old-to-new ledger if changed. Never use PK alone for idempotency. |
| `name` | VARCHAR(50); NULL no | `name` / CharField(50); NULL no | Preserve value after type/null/length validation. |
| `base_url` | VARCHAR(500); NULL no | `base_url` / CharField(500); NULL no | Preserve value after type/null/length validation. |
| `notifications_url` | VARCHAR(500); NULL no | `notifications_url` / CharField(500); NULL no | Preserve value after type/null/length validation. |
| `last_checked` | DATETIME; NULL yes | `last_checked` / DateTimeField; NULL yes | Preserve value after type/null/length validation. |
| `robots_ok` | BOOLEAN; NULL no | `robots_ok` / BooleanField; NULL no | Preserve value after type/null/length validation. |

### notifications -> recruitment.Notification

| Source column | SQLite type / nullable | Target field / type / nullable | Treatment |
| --- | --- | --- | --- |
| `id` | INTEGER; NULL no | `id` / BigAutoField; NULL no | Preserve if available; explicit old-to-new ledger if changed. Never use PK alone for idempotency. |
| `source_id` | INTEGER; NULL yes | `source_id` / ForeignKey; NULL yes | Resolve recruitment.Source through the parent mapping; preserve NULL only if permitted. |
| `title` | VARCHAR(500); NULL no | `title` / CharField(500); NULL no | Preserve value after type/null/length validation. |
| `url` | VARCHAR(500); NULL no | `url` / CharField(500); NULL no | Validate official URL without weakening restrictions. IDs 17 and 18 fail; do not invent replacements. |
| `apply_url` | VARCHAR(500); NULL yes | `apply_url` / CharField(500); NULL yes | Preserve nullable value and official-domain validation; no live application request. |
| `pdf_path` | VARCHAR(500); NULL yes | `pdf_path` / CharField(500); NULL yes | Original immutable file/path/hash -> proposed separate private copy and mapping; no move, overwrite or public media route. |
| `raw_text` | VARCHAR; NULL yes | `raw_text` / TextField; NULL yes | Preserve value after type/null/length validation. |
| `published_on` | DATE; NULL yes | `published_on` / DateField; NULL yes | Preserve value after type/null/length validation. |
| `last_date` | DATE; NULL yes | `last_date` / DateField; NULL yes | Preserve value after type/null/length validation. |
| `age_cutoff_date` | DATE; NULL yes | `age_cutoff_date` / DateField; NULL yes | Preserve value after type/null/length validation. |
| `status` | VARCHAR(20); NULL no | `status` / CharField(20); NULL no | Preserve value after type/null/length validation. |
| `ingested_by` | VARCHAR(20); NULL no | `ingested_by` / CharField(20); NULL no | Preserve value after type/null/length validation. |
| `last_verified` | DATETIME; NULL yes | `last_verified` / DateTimeField; NULL yes | Preserve value after type/null/length validation. |

### posts -> recruitment.Post

| Source column | SQLite type / nullable | Target field / type / nullable | Treatment |
| --- | --- | --- | --- |
| `id` | INTEGER; NULL no | `id` / BigAutoField; NULL no | Preserve if available; explicit old-to-new ledger if changed. Never use PK alone for idempotency. |
| `notification_id` | INTEGER; NULL no | `notification_id` / ForeignKey; NULL no | Resolve recruitment.Notification through the parent mapping; preserve NULL only if permitted. |
| `post_name` | VARCHAR(200); NULL no | `post_name` / CharField(200); NULL no | Preserve value after type/null/length validation. |
| `vacancies` | INTEGER; NULL yes | `vacancies` / IntegerField; NULL yes | Preserve value after type/null/length validation. |
| `salary` | VARCHAR(100); NULL yes | `salary` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `age_min` | INTEGER; NULL yes | `age_min` / IntegerField; NULL yes | 32 source rows have age_min > age_max; no guessed correction, zeroing or dropped limits. |
| `age_max` | INTEGER; NULL yes | `age_max` / IntegerField; NULL yes | Preserve evidence; invalid age pairs require approved correction or private archival of the related graph. |
| `qualification_text` | VARCHAR(500); NULL yes | `qualification_text` / CharField(500); NULL yes | Preserve value after type/null/length validation. |
| `required_degree` | VARCHAR(100); NULL yes | `required_degree` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `required_branch` | VARCHAR(100); NULL yes | `required_branch` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `min_percentage` | FLOAT; NULL yes | `min_percentage` / FloatField; NULL yes | Preserve value after type/null/length validation. |
| `experience` | VARCHAR(50); NULL yes | `experience` / CharField(50); NULL yes | Preserve value after type/null/length validation. |
| `gender_restriction` | VARCHAR(20); NULL yes | `gender_restriction` / CharField(20); NULL yes | Preserve value after type/null/length validation. |
| `state_restriction` | VARCHAR(50); NULL yes | `state_restriction` / CharField(50); NULL yes | Preserve value after type/null/length validation. |
| `description` | TEXT; NULL yes | `description` / TextField; NULL yes | Preserve value after type/null/length validation. |
| `confidence` | VARCHAR(10); NULL yes | `confidence` / CharField(10); NULL yes | Preserve value after type/null/length validation. |
| `needs_review` | BOOLEAN; NULL yes | `needs_review` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `source_clause` | TEXT; NULL yes | `source_clause` / TextField; NULL yes | Preserve value after type/null/length validation. |
| `source_page` | INTEGER; NULL yes | `source_page` / IntegerField; NULL yes | Preserve value after type/null/length validation. |
| `criteria_hash` | VARCHAR(64); NULL yes | `criteria_hash` / CharField(64); NULL yes | Preserve value after type/null/length validation. |

### eligibility_results -> eligibility.EligibilityResult

| Source column | SQLite type / nullable | Target field / type / nullable | Treatment |
| --- | --- | --- | --- |
| `id` | INTEGER; NULL no | `id` / BigAutoField; NULL no | Preserve if available; explicit old-to-new ledger if changed. Never use PK alone for idempotency. |
| `profile_id` | INTEGER; NULL no | `profile_id` / ForeignKey; NULL no | Resolve accounts.Profile through the parent mapping; preserve NULL only if permitted. |
| `post_id` | INTEGER; NULL no | `post_id` / ForeignKey; NULL no | Resolve recruitment.Post through the parent mapping; preserve NULL only if permitted. |
| `verdict` | VARCHAR(10); NULL no | `verdict` / CharField(20); NULL no | Preserve value after type/null/length validation. |
| `reasons` | VARCHAR(1000); NULL yes | `reasons` / TextField; NULL yes | Preserve verbatim in Django TextField; do not regenerate or parse into fabricated per-rule checks. |
| `quoted_clause` | VARCHAR(500); NULL yes | `quoted_clause` / TextField; NULL yes | Preserve verbatim in TextField; no truncation. |
| `checked_on` | DATETIME; NULL no | `checked_on` / DateTimeField; NULL no | Preserve value after type/null/length validation. |
| `result_status` | VARCHAR(20); NULL no | `result_status` / CharField(20); NULL no | Preserve pending/saved/applied/ignored and owned relationships; source has two Applied entries under unowned profile 1. |
| `applied_on` | DATETIME; NULL yes | `applied_on` / DateTimeField; NULL yes | Preserve original first-application timestamp; do not fill it with migration time. |
| `application_ref` | VARCHAR(100); NULL yes | `application_ref` / CharField(100); NULL yes | Preserve value after type/null/length validation. |
| `application_notes` | TEXT; NULL yes | `application_notes` / TextField; NULL yes | Preserve value after type/null/length validation. |
| `last_verified` | DATETIME; NULL yes | `last_verified` / DateTimeField; NULL yes | Preserve value after type/null/length validation. |
| `criteria_hash` | VARCHAR(64); NULL yes | `criteria_hash` / CharField(64); NULL yes | Preserve exactly; no recomputation. |

### alerts -> notifications.Alert

| Source column | SQLite type / nullable | Target field / type / nullable | Treatment |
| --- | --- | --- | --- |
| `id` | INTEGER; NULL no | `id` / BigAutoField; NULL no | Preserve if available; explicit old-to-new ledger if changed. Never use PK alone for idempotency. |
| `type` | VARCHAR(30); NULL no | `type` / CharField(30); NULL no | Preserve value after type/null/length validation. |
| `notification_id` | INTEGER; NULL yes | `notification_id` / ForeignKey; NULL yes | Resolve recruitment.Notification through the parent mapping; preserve NULL only if permitted. |
| `post_id` | INTEGER; NULL yes | `post_id` / ForeignKey; NULL yes | Resolve recruitment.Post through the parent mapping; preserve NULL only if permitted. |
| `message` | VARCHAR(500); NULL no | `message` / CharField(500); NULL no | Exact private historical message. No reassignment, broadcast, delivery or regeneration. |
| `created_at` | DATETIME; NULL no | `created_at` / DateTimeField; NULL no | Preserve value after type/null/length validation. |
| `dismissed` | BOOLEAN; NULL no | `dismissed` / BooleanField; NULL no | Preserve value after type/null/length validation. |
| `user_id` | INTEGER; NULL yes | `user_id` / ForeignKey; NULL no | APPROVED and executed: all 28 NULL owners preserved in private archive. No normal Alert insertion or user assignment. |

### alembic_version

`version_num` VARCHAR(32), nonnullable primary key: preserve its sole row as source migration evidence in the backup/manifest. It does not become a Django migration record and no legacy upgrade is executed.

## Target-only fields and tables

| Target | Explicit proposed treatment |
| --- | --- |
| User.username | Deterministic unique migration username from source snapshot/table/ID; preserve source identity in ledger; no random collision-based matching. |
| User.is_active | Legacy schema has no equivalent. Proposed active default must be documented with account verification preserved. |
| User.is_staff / is_superuser / groups / permissions | No blanket escalation from legacy admin role. Explicit least-privilege admin access decision; existing target permissions preserved. |
| User.otp_target | NULL; no transferable email destination proof exists in source. |
| Source.code / enabled / ingestion status/error | No fabricated ingestion history. Explicit source-code/default mapping; no ingestion or schedule runs. |
| Notification.review_state / is_current | All 64 proposed notifications pending review, current legacy version, no supersedes. Publication remains a separate review action; SQL insertion never implies approval. |
| Notification.ingestion_key / content_hash / supersedes | Do not manufacture revision history; ledger records source identity. New hashes only if clearly labelled migration content hashes; preserve originals separately. |
| EligibilityResult.checks | Empty list, because original per-rule JSON is unavailable; preserve original reasons/clauses, never fabricate checks. |
| EligibilityResult.input_hash / notification_seen_hash | Empty unknown fingerprint, not current evaluation proof. No automatic recheck/alert creation during migration. |
| Alert.read_at / event_key / deadline_on | Preserve unknown as NULL; dismissed is preserved separately. Never invent read time or event provenance. |
| Alert.email_state / attempt/sent times / claim | Suppressed with no sending claim; historical import must never enqueue mail. |
| AuthThrottleBucket, IngestionRun, DeliveryRecovery | No legacy equivalent; preserve existing target rows, create none from invented events. |
| django_session | No compatible signed Django sessions in source; do not copy legacy sessions here. |
| django_migrations, content types, permissions, groups, admin log and M2M tables | Preserve existing Django infrastructure; do not replace with Alembic or seed records. |
| Migration run/record ledger and private legacy archive | Archive already preserved; ledger models and reviewed migration 0003 are applied to the application database. Unique snapshot/source identities, policy/archive hashes, target mappings and aggregate ledger checksum are tested with synthetic fixtures and verified against all actual imported mappings. |

## Exclusions and decisions

No source record has been discarded. All 535 domain records have one disposition: 246 actually archived and 289 actually imported. Zero rows are excluded from preservation; archived rows are deliberately excluded from active candidate-facing models. Sensitive field values are explicitly omitted from sanitized mirrors as described above, while unchanged source/backups retain them. 289 active inserts and zero reuses have now committed after explicit final authorization. The typed preparation planner now validates nonempty targets without writes: exact equivalent logical records can be reused, unrelated primary-key collisions map to free IDs, and conflicting identities stop. The earlier archive-only planner remains conservative. Password compatibility and conservative publication/permission mapping are tested; the exact approved import has completed.


## Reviewed preparation decisions, now applied (15 December 2026)

This section supersedes earlier proposed/default treatments for these fields.
The exact current mapping is in [the typed dry-run](django-phase10-preparation-dry-run.json)
and implementation audit in [the executor audit](django-phase10-executor-audit.md).

- Password: validated original format, wrapped `gmlegacy$` without changing its
  digest or binary salt; 127 characters. Both proposed accounts supported; zero
  known reset requirements. No real password changed or real plaintext tested.
- User: deterministic `legacy_<snapshot-prefix>_<id>` username, normalized email,
  original role/preferences/verification; active with no staff/superuser/groups
  grants. Populated temporary authentication tokens stop planning; none found.
- Profile 2 remains owned by User 2; all 107 active evaluations retain that owner.
  No Profile 1 record or dependent history enters active operations.
- All eight sources: `code=NULL`, `enabled=False`; no invented ingestion state.
- All 64 notifications: pending review, current legacy version, no supersedes;
  deterministic snapshot/ID ingestion key, SHA-256 of original raw text for content
  hash, and original valid URLs. Original criteria hashes are unchanged.
- All 31 PDF references: private relative `legacy/<snapshot>/<original-relative>`
  destinations now copied and verified byte-for-byte. No source file was moved.
- Evaluations: source historical fields preserved; unavailable checks are `[]`,
  input/notification-seen fingerprints are empty unknown values. No recalculation.
- Sessions and alerts: zero active proposals. Archive dispositions unchanged.
- New ledger: source hash, policy/archive hash, source table/ID, disposition,
  destination model/ID and payload checksum; no credential payloads. Its schema
  is now applied to the application target; the approved real import has completed.

Source domain accounting is now 535 = 246 privately archived + 289 actually
inserted, with zero reuses/exclusions. No source identity is lost.


## Actual final execution (supersedes preparation-only status above)

The user explicitly authorized final execution from `3ed9fb5`. All preparation
field transformations were implemented exactly as reviewed. All 289 actual
payloads match those typed mappings, all FK/IDs reconcile, and the 246 archived
records retain their original relationships outside active models. No extra
record, overwrite, active legacy session, administrative grant or reevaluation
was produced. User passwords preserve their original salt/digest with only the
algorithm wrapper; no actual login or upgrade was attempted. Historical role
labels are retained without Django staff/superuser/group/permission grants.

The ledger schema is now applied. One complete run contains 289 inserted, 246
archived and one Alembic evidence entry (536 total). Source domain accounting is
535 = 289 actually inserted + 246 actually archived + 0 reused + 0 excluded.
All 31 private PDF copies match original bytes and safe parsing; original files
remain unchanged. All 64 notifications are pending, all eight sources disabled.
No publication or real email/scheduling has occurred. Earlier 'proposed' target
field descriptions and staged-schema notes document the preparation checkpoint;
this section and the final reconciliation record their actual completed treatment.
