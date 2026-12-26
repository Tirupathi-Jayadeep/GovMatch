# Phase 11 final post-migration audit

Audit date: 15 December 2026, Asia/Calcutta. Starting branch `django-migration`,
clean working tree, HEAD verified as
`a2f574b8361de101b25afd5b8cf7f4985251a7b3`. Phase 10 Markdown reports and JSON
reconciliation/plans/schema/execution evidence were inspected before changes.
`main` remains `52947557caac1256128984199064bfc3b371b9e9`.

**Decision: Deployment-ready with manual prerequisites.** The publication gap
identified here is fixed and application regressions pass. This is not deployed
production acceptance: real credentials, host/DB permissions, SMTP/OAuth/TLS,
administrator provisioning, the 64 recruitment decisions and production DR remain
explicit manual gates. No subsequent migration phase is proposed.

## Architecture and scope

Django is the only web implementation, with PostgreSQL ORM models/migrations:
`accounts` owns email-based users, profiles, OTP/reset state, sessions and throttles;
`recruitment` owns sources/notifications/posts, human review, explicit ingestion
and the import ledger; `eligibility` owns deterministic evaluation, stored history
and candidate tracking/dashboard; `notifications` owns alerts, outbox claims and
audited delivery recovery. Templates remain DTL with existing GovMatch CSS/JS.
WSGI is `config.wsgi:application`; ASGI is `config.asgi:application`. WhiteNoise
serves collected static files; Django mediates private recruitment PDFs. Startup
does not run ingestion, evaluate matches, send messages or install a scheduler.

Inspected current settings, models, migrations, views/URLs, forms, authentication,
middleware/security headers/logging, evaluator/tracking, ingestion, delivery/
recovery services, packaging, dependency declarations and CI. No unnecessary
dependencies or infrastructure were added; Phase 11 adds no schema migration.

Baseline tracked search found **75 files** with FastAPI/Starlette/SQLModel/Alembic
references, classified individually in [the inventory](django-phase11-legacy-references.json).
Intentional categories: frozen `app/` oracle/SQLModel/password/schema evidence;
Alembic migration history; archived mixed code/tests; parity/reference contracts;
verification-only optional SQLModel/Alembic declarations; packaging/intact-history
references; a session-duration comment; and documentation explicitly retiring the
old implementation. `eligibility/parity.py` imports the original engine only
inside the explicit verification function. Active Django/ingestion code has no
FastAPI/Starlette/SQLModel web dependency. Retained subprocess tests block legacy
imports during Django/WSGI/ASGI startup. No frozen material was deleted or edited.

## Findings and necessary fix

**Publication visibility gap, fixed:** an owner dashboard could display stored
evaluations for pending notifications. The actual migrated owner had 107 such
rows in the dashboard base query, despite public listing/detail/API guards.
`eligibility/dashboard.py` now limits dashboard/saved/applied/search/count/recent
panels and linked alert panels to approved recruitment; source options are scoped
the same way in `eligibility/tracking_forms.py`. Actual users now see zero pending
dashboard rows. A new regression covers pending and rejected rows, counts,
search, source options, recent results/alerts and preservation of stored history.
Dedicated owner-scoped historical evidence remains available; no stored result,
application field, rule or verdict changed. [Actual read-only checks](django-phase11-dashboard-check.json)
verify all three dashboard templates for both migrated users without login/writes.

**Manual environment finding:** `pip check` in the inherited local tool environment
fails because unrelated Selenium 4.35.0 requires typing-extensions ~=4.14.0 while
4.16.0 is installed. Neither dependency/pin is a GovMatch runtime requirement.
No shared package was downgraded or requirement weakened. A clean production
virtualenv and successful dependency check are mandatory before deployment.

**Manual privilege finding:** the local PostgreSQL role is not superuser, does
not have CREATEROLE/bypass-RLS, but has CREATEDB for retained tests/restore. It is
not an accepted least-privilege production runtime role. No live role/table grant was changed; PUBLIC CONNECT is revoked only on the two
new isolated restore databases.
Provision separate runtime/migration credentials and verify actual remote DB TLS.

## Database, account and record integrity

The repeatable read-only [integrity audit](django-phase11-integrity.json) compares
every imported ORM payload with its source-derived typed mapping, source/target
ledger identity/hash and foreign-key mapping. It verifies the complete immutable
archive/context, validated PostgreSQL constraints/indexes, PDF content and source
checksums. The target fingerprint is still exactly Phase 10's:
`78c13e9653ff31b4c7e855152bddf9c22d31b3b08c297e736033075d61ab4041`.

| Population | Source | Actual active import | Private archive |
| --- | ---: | ---: | ---: |
| Users | 2 | 2 | 0 |
| Legacy sessions | 6 | 0 | 6 |
| Profiles | 2 | 1 | 1 |
| Sources | 8 | 8 | 0 |
| Notifications | 66 | 64 | 2 |
| Posts | 141 | 107 | 34 |
| Eligibility results | 282 | 107 | 175 |
| Alerts | 28 | 0 | 28 |
| Domain total | **535** | **289** | **246** |

All 535 source identities reconcile: 289 inserted, 246 archived, zero record
exclusions/reuses. The complete ledger has 536 entries, including one Alembic
evidence row, and one completed run. Its aggregate checksum matches Phase 10.
All payloads, ownership and parent mappings match; no missing/orphan mapped row,
duplicate full migration identity, unvalidated constraint or invalid index found.
Four semantic normalized-URL duplicate candidate groups remain a recruitment
review matter, not a reason to merge/delete preserved source records.

The original SQLite schema has no username column. The two deterministic
`legacy_<snapshot-prefix>_<source-id>` usernames remain unchanged; it would be
incorrect to claim an original username was copied. Original normalized email
identities, roles/statuses/preferences and compatible password salt/digests are
preserved without logging email addresses or hashes. Both users retain no staff,
superuser, group or explicit permission grants. The historical admin label grants
no Django Admin/recruitment editing access.

Profile 2 remains owned by User 2, and all 107 evaluations retain that owner/post
relationship and source `pending` tracking status. There are no active Saved/
Applied records or alerts to invent: both historical Applied records belong to
archived unowned Profile 1. Existing saved/application transition, first-date,
notes/reference preservation and cross-user tests pass with controlled fixtures.

**Authentication:** the new controlled legacy-credential request test proves wrong
password nonmutation, valid Django login, preferred-hasher upgrade, rotated session
ID, hashed UserSession token, own-profile scope, POST logout and rejection of a
replayed old cookie, with zero real mail. Existing OTP, reset, OAuth mocks, expiry,
revocation, CSRF and account-isolation tests also pass. No real account login/reset
or hash upgrade ran. Real owner acceptance remains manual because plaintext
passwords are unknown and normal first-login encoding upgrade is a real write.

## Archive and private-file security

The existing six-file private archive stays outside active ORM/public storage.
Reconstruction checks verify 246 archived records, the sanitized 536-node context,
original IDs/relationships, reason codes and timestamp. Manifest SHA-256 remains
`261283d94f9aa8f7b948602051b6464b93c1c803c4997cc26709d187ec8f6019`;
all file hashes and modification times are unchanged. Windows ACL verification
permits only operator/SYSTEM. Normal users cannot route to it; runtime service
deployment must not grant archive/backup/source access.

Profile 1 and all dependent unowned history, 28 unowned alerts, Notifications
17/18, reversed-age posts and their dependent history remain isolated. No owner
was inferred and no archived result was recalculated. Six legacy sessions retain
only inactive historical metadata; usable tokens were omitted. The token-free
archive/context omits sensitive password/OTP/reset values; originals remain in
the protected source/backups. Actual active session stores remain empty. Recovery
procedures preserve evidence and require deliberate operator action.

All 31 original PDFs and active private copies match the recorded SHA-256 values,
parse safely, contain no forbidden active content and resolve within private
storage. They also match all 31 corresponding live official PDF responses exactly.
Public/candidate requests cannot retrieve pending details/PDFs; authorized reviewers
can inspect them. Approved recruitment PDFs are intentionally public documents,
not private candidate attachments. Path/size/PDF validation remains enabled.

All **100 protected artifacts** remain byte-for-byte unchanged, including original
SQLite, original PDFs, rules, golden data and reference evidence. Old backups
remain unchanged. No historical eligibility result was recomputed.

## Actual backup and restore

[Restore evidence](django-phase11-restore.json): created a new private actual-data
PostgreSQL dump and independent copies of all 31 active PDFs; restored only into
new absent database `govmatch_restore_c063dea15ed444a1bd56e7a4ea20f04f`.
All 22 table counts/full payload fingerprints match the populated source, 22 FK
orphan checks return zero, constraints validate, and an isolated Django process
passes health/migration/full reconciliation against its restored DB/PDF root.
Original/live data and all earlier backups remain unchanged. No DROP/TRUNCATE,
overwrite, restore-over-live or cleanup occurred. New backup location/checksum
and PDF manifest are in that evidence JSON; `.tmp` directories are permanent.

The first rehearsal restored successfully but its initial verifier serialized
timestamps in Asia/Calcutta. A read-only UTC comparison proved complete equality;
the verifier was corrected to UTC, and a second independently new rehearsal passed
the full checks. The first DB `govmatch_restore_c758aa71b1a6486a9bc525acc6a46795`
and `.phase11-restore-20261215T165549-a0934e42.tmp` remain retained as evidence.
The successful snapshot is `.phase11-restore-20261215T165719-8c191724.tmp`, dump
SHA-256 `2772898d00c25924626f890cfc4a99283f3a52141964f57c026eac1eda11f3ac`.

This proves restoration of the actual populated **local** database/active files,
not remote production/offsite storage, global roles/grants, archive offsite restore,
RPO/RTO or disaster recovery on a separate host. Those remain manual acceptance.

## Recruitment review

[All 64 individual reviews](django-phase11-recruitment-review.md) include ID/title,
official publisher/domain/URL, live result, dates, every related post/age/qualification
excerpt, PDF evidence, duplicates/parent gaps and recommended action/reason.
All recommendations are **request correction**; none is an approval or state change.

All 64 URL formats/domains validate. Bounded live checks: **49 HTTP 200, six 404,
five 301, four connection timeouts**. Redirects were not followed and no retries
or ingestion ran. Thirty-one retained PDF hashes match their live official
responses; other successful URLs do not thereby establish accurate recruitment
facts. Official checks are [recorded individually](django-phase11-official-links.json).

There are 53 missing deadlines; the remaining 11 stored deadlines are expired.
Nine notifications lack active posts (31,33,35,38,40,41,44,48,59). Duplicate URL
candidates: 12/19,13/20,14/21,15/22. Twenty-two amendment/update/supplementary titles
lack a verified parent link. Publication/title-date discrepancies occur at 49/51/53.
No missing criteria/date/relationship was invented. All 64 remain pending; all
eight ingestion sources remain disabled. No real job or email was queued.

## Production and integration verification

[Synthetic production evidence](django-phase11-production-check.json) proves
configuration rejection/headers/error behavior with fake integration configuration:
`DEBUG=False`, explicit hosts and HTTPS origins, secure CSRF/session settings,
HTTPS redirect even with an untrusted spoofed scheme header, HSTS/CSP/no-sniff/frame
headers, private/no-store auth responses and generic 400/404/500 pages. `collectstatic`
succeeded with **533 files** and a compressed manifest in an isolated root.
The configured 60-second DB connection age and connection health checks were
inspected; transaction/concurrency/rollback regressions pass. Runtime credentials
are environment-driven, not hardcoded.

A real loopback **Uvicorn ASGI** process with DEBUG=False passed health, empty
recruitment search JSON, pending detail/PDF/archive 404 and anonymous dashboard
login redirection. [HTTP evidence](django-phase11-http-check.json) is local testing,
not HTTPS deployment. WSGI/ASGI import isolation is tested. The temporary server
is stopped after verification; no application was deployed.

Current environment is development, with DEBUG=True; SMTP host/credentials and
Google client ID/secret are absent. [Presence-only configuration evidence](django-phase11-integration-config.json)
prints no secret values. Production SMTP requires encrypted configured delivery
and refuses console fallback. Delivery preferences, event uniqueness, claim UUIDs,
failure state and no automatic failed/sending retry are covered by mocked tests;
operator recovery requires provider evidence and stopped workers. SMTP exactly-once
acceptance is not claimed. No real SMTP session or message occurred.

Google code validates one-time state, verified email, subject binding, inactive
accounts, malformed/provider errors and safe redirect behavior in mocked tests.
Real client credentials/consent/domain/callback acceptance are not verified.
HTTPS certificate, external proxy, trusted client IP propagation, actual remote DB
TLS, cookie behavior on the real hostname, renewal and production logs are manual.
No certificate or OAuth setting changed. Guidance follows the linked
[Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
and [Google OAuth documentation](https://developers.google.com/identity/protocols/oauth2/web-server);
the [ordered deployment plan](django-phase11-deployment-checklist.md) records exact gates.

## Regression results and limitations

Python 3.13; Django 5.2.20; PostgreSQL 17.12. Tests use new retained PostgreSQL
databases with DELETE-only fixture cleanup and in-memory/mocked mail/providers.

| Check | Actual result |
| --- | --- |
| Django system check | Passed, zero issues |
| `makemigrations --check --dry-run` | Passed, no changes |
| `migrate --check` | Passed, no pending migration; no live migrate ran |
| Full PostgreSQL suite | **261 run: 260 passed, one skipped**, 246.684s, process exit 0 |
| New focused login/publication tests | **2 passed**, 3.408s |
| Retained reference pytest | **42 passed**, 10.82s |
| Eligibility differential parity | **1,271 comparisons, zero mismatches** (744 golden + 527 supplemental) |
| Ingestion extraction parity | Passed in full Django suite, original-fallback comparison |
| Golden-label utility | Nine non-null label fields; its printed 100% is label completeness, not an extraction accuracy measurement |
| Protected evidence | **100 verified**, none unavailable |
| Real populated local backup/restore | Passed after UTC-verifier correction; live untouched |
| Production settings/static/error smoke | Passed with synthetic configuration; no live TLS/providers |
| Actual-data dashboard checks | Passed read-only for both migrated users; zero pending rows |
| Ruff | Passed across maintained Django code and all scripts |
| Release build/inspection | Passed, **270 files**, private data/credentials excluded |
| Extra environment `pip check` | Failed on unrelated inherited Selenium/typing-extensions constraint; clean deployment environment required |
| Real-owner login, SMTP, OAuth, production TLS/roles/DR | **Unverified**, exact manual procedures documented |

The skip is the existing Windows real-symlink test, not a removed/weakened check.
The full test DB `govmatch_verify_92526e0d93134153ba28d1647f351b93` is retained.
No remote CI was triggered because no Git remote is configured; local equivalent
commands ran. Local tests are not a vulnerability scan or certification of all
current/future dependencies. Freeze/review the clean target environment before
deployment; no speculative dependency upgrade was introduced by this audit.

Manual prerequisites include dedicated administrator approval, publication review,
production runtime credentials/grants/network, clean dependency installation,
provider acceptance, live HTTPS, monitoring and remote backup/recovery acceptance.
No critical known application/data-integrity defect remains after the dashboard
fix, but these prerequisites prevent claiming fully verified production readiness.

All work stays on `django-migration`; no actual user/password/recruitment record,
original/archived data, eligibility rule, provider setting or `main` was modified.
The delivery message records the final commit and clean working tree. **STOP.**
