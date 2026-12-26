# Phase 11 manual verification and acceptance procedures

These steps are **not executed deployment actions**. Use controlled staging
accounts first. Real credentials, provider settings, publication and production
changes require their respective owner's authorization. Never send passwords,
hashes, session cookies, OTPs or OAuth codes to chat, tickets or shared logs.

## Real migrated account login/logout

**Why/manual boundary:** Both real accounts have the exact compatible legacy
salt/digest wrapper. Plaintext passwords are unknown. Controlled PostgreSQL tests
prove real login routing, failed-password nonmutation, successful upgrade, session
rotation, hashed server token, logout and stolen-cookie invalidation. They do not
prove a real owner can complete email/2FA on the final public origin.

**Requires:** owner present with their password; approved environment; explicit
permission for real mail if OTP/verification is required. No administrator needs
to learn the password. Successful first legacy authentication normally upgrades
the stored encoding to Django's preferred hasher while preserving the password;
obtain the owner's/operator's consent for that normal write. Do not bypass the
hasher or force a reset to make the test pass.

1. Confirm the intended target and private log configuration. Use a new browser
   session on the correct HTTPS origin and the existing email address.
2. Owner enters credentials directly. Complete an authorized OTP flow if needed.
   A failed attempt must not reset/replace the account password; stop rather than
   repeated attempts that could trigger throttling.
3. Confirm the account role/status and owned profile: Profile 2 belongs to User 2;
   Profile 1 is unassigned archive evidence and must never appear. User 1's old
   admin label grants no Django Admin/recruitment editing access.
4. Confirm session/CSRF cookie security flags in local developer tools without
   exporting values. An authorized read-only operator can verify a new active
   `accounts_user_session` row, hashed token storage and rotated Django session ID
   without displaying token/hash values.
5. POST logout using the rendered CSRF-protected form. The server session is
   inactive, the Django session is cleared, and subsequent private requests redirect
   to login. In controlled staging only, test a saved old cookie locally to prove
   it no longer authenticates; never retain it in evidence.
6. Verify two controlled users cannot read/edit each other's profiles, evaluations,
   application notes, alerts or exports. The 107 migrated evaluations remain
   private owner history; no GET/review procedure recalculates them.

**Expected:** successful owner authentication/logout with strict isolation; no
reset, privilege escalation or archived/unowned data adoption. Real-owner steps
remain unverified until the owner performs them.

## Recruitment publication acceptance

**Requires:** authorized verified/staff/admin reviewer with relevant model
permissions, official documents and evidence recording. No review approval ran.

1. Work through every ID in [the 64-record report](django-phase11-recruitment-review.md).
   Compare full circular title, organization, dated issue, applications/deadline,
   age cutoff, every role/qualification/age band and source clause/page.
2. Compare amendment/corrigendum/vacancy-update chains by cycle and signed dates.
   RRBs XV documents 23–31 and CSA XVI documents 45–48 are candidates to review
   together, not preassigned parent links. A later filename or `_latest` URL does
   not prove chronology or accuracy. Record evidence for each proposed link.
3. Resolve 12/19, 13/20, 14/21 and 15/22 normalized-URL duplicate candidates without
   deletion/automatic merging. Landing/category pages are not complete circulars.
4. For missing/expired deadlines, obtain documentary evidence; do not infer open
   status from a successful URL. Investigate title-date discrepancies at 49/51/53.
   Nine notices lack active posts because preservation did not revive invalid
   archived criteria; any correction requires new, documented valid evidence.
5. Keep all records pending until the authorized decision. If criteria correction
   changes active recruitment data later, preserve source/history and audit the
   change; do not rewrite historical eligibility verdicts.
6. In controlled staging, verify an approved fixture appears in list/search/API/
   dashboard, while pending/rejected/archived fixtures do not. Pending PDFs/details
   must return 404 to candidates; an authorized reviewer may inspect them.

**Expected:** a recorded human decision per notification, not bulk approval.
All 64 currently remain pending; this audit recommends correction, not publication.

## SMTP and email recovery

**Why/manual:** configuration and mocked success/failure/deduplication/recovery
tests pass. No provider connection, real message or sender authorization is proven.
**Requires:** mail operator, provider credentials and explicit approval for a
limited send to a consenting controlled recipient; never use real candidates.

1. Configure the authorized SMTP host, correct port, credentials and sender through
   private environment injection. Choose provider-required STARTTLS (usually 587)
   or implicit SSL (usually 465), never both or plaintext production mail. Verify
   DNS sender authorization and certificate identity with the provider.
2. In controlled staging, send exactly one authorized verification/test message.
   Record only provider acceptance/reference and receipt, not recipient/token/body.
   Test wrong credentials/unavailable delivery using sandbox or mocked transport,
   not repeated real sends. Acceptance is not proof of inbox delivery.
3. Exercise notification preferences and duplicate event suppression with controlled
   accounts. Generation without `--send-email` still writes local alerts/outbox;
   do not run these commands on live data merely as a read-only check.
4. Inspect recovery without modification: `python manage.py recover_alert_delivery`.
   For failed/stuck sending claims, stop all workers, inspect provider logs and use
   the reviewed `--claim/--action/--operator/--evidence/--workers-stopped` procedure
   in [Phase 9 operations](django-phase9-operations.md). Retry requires positive
   evidence that no message was accepted (`--not-delivered`). Ambiguous acceptance
   must be suppressed or left for investigation; exactly-once SMTP is not claimed.
5. Do not install/enable any schedule or run `--send-email` in this audit.

**Expected:** confirmed permitted delivery and recorded recovery decisions without
duplicate external sending. Live verification remains unverified.

## Google OAuth

**Requires:** provider administrator to inspect client/consent configuration,
controlled test identity and explicit approval for any settings changes. This
phase did not modify real credentials/settings or contact Google's login flow.

1. Confirm the client type and authorized HTTPS origin; callback must exactly
   match `https://<approved-host>/auth/callback`, including path/scheme/port.
   Inject `GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET` privately. Use test users in the
   consent configuration where required. See [Google's web-server OAuth guide](https://developers.google.com/identity/protocols/oauth2/web-server).
2. Start login from the approved HTTPS site using a controlled identity. Confirm
   callback uses the same origin and the server-generated one-time state. Do not
   record authorization query strings, codes or access tokens in any proxy log.
3. Verify login binds the verified email and stable Google subject correctly.
   Existing conflicting subjects must fail. Unverified email/inactive local users
   must not gain access. Use controlled staging records, not altered real accounts.
4. In staging, test missing/wrong/replayed state, denied consent, missing code,
   malformed provider responses and network failure; errors must not expose secrets.
   These paths have mocked regression coverage; the real provider is unverified.

**Expected:** correct controlled identity login or safe failure, with no unintended
account linking. Production credentials and provider/domain acceptance remain manual.

## Production host, HTTPS and least privilege

**Requires:** deployment/infrastructure and DBA authorization. No deployment or
certificate work ran. Synthetic production tests are not a real TLS endpoint.

1. Follow the ordered checklist. Use a clean non-inherited virtualenv and require
   `pip check` success. Local `pip check` reports unrelated installed Selenium
   4.35.0 versus typing-extensions 4.16.0; neither Selenium nor that pin is a
   GovMatch runtime requirement. Do not downgrade shared tools or claim the current
   tool environment is a clean production environment.
2. Create separate least-privilege runtime credentials. Inspect role flags/ownership
   using DBA tools: no superuser/CREATEDB/CREATEROLE/replication/bypass-RLS; only
   required schema/DML/sequence grants. Confirm unrelated schemas/databases and
   DDL operations are denied in staging. The current local role deliberately has
   CREATEDB for test/restore allocation; it is not a reviewed production runtime role.
3. Validate remote DB encryption/server identity and connection pooling/health
   checks under the actual network. Do not rely on the loopback test's `prefer` mode.
4. Install/verify the authorized certificate chain, hostname, expiry and renewal.
   Through the real proxy, test HTTP-to-HTTPS redirection, HSTS, CSP, no-sniff,
   frame denial, secure cookies and CSRF origin rejection. Check invalid Host
   responses and generic 400/404/500 pages without tracebacks.
5. Prove forwarded scheme/IP headers are overwritten only by the trusted proxy,
   worker ports are private, and distinct clients retain distinct authentication
   limiter IPs. Do not trust arbitrary internet forwarded headers.
6. Run `check --deploy` with the actual secrets/host/SMTP configuration. Configure
   safe logs and monitor health/DB/disk/certificates/delivery failures. Restrict log
   access/retention. Synthetic tests used fake SMTP/OAuth hosts and no real sends.

**Expected:** actual host/network/security acceptance recorded by administrators;
all these production-infrastructure checks remain manual, not silently passed.

## Backup, isolated restore and disaster recovery

**Local actual-data restore: passed.** A new private post-migration dump and active
PDF snapshot were restored to `govmatch_restore_c063dea15ed444a1bd56e7a4ea20f04f`.
All 22 table payload fingerprints/counts match, 22 orphan checks pass, all 31 PDF
copies match and isolated Django health/reconciliation pass. Source/live DB and
old backups remained unchanged. The first rehearsal's verifier used non-UTC
timestamp serialization; read-only UTC comparison proved equality, and a second
new database passed the corrected full verifier. Both rehearsal databases and
directories are retained; no DROP/cleanup occurred. PUBLIC CONNECT is revoked
on both new restore databases; live database ACLs were not changed.

**Production DR manual requirements:** an infrastructure operator must verify
production/offsite backup access, encryption/retention, private archive/original
evidence backups, separate cluster-role/grant provisioning, storage failure recovery
and agreed RPO/RTO. The local restore used the immutable archive/source in place;
it does not demonstrate their restoration from an offsite copy.

1. Create a new private directory and previously absent isolated target. Record
   source DB name, timestamp, schema/app version, table counts and checksums.
2. Dump current populated PostgreSQL and copy active private PDFs with checksums.
   Preserve and back up the immutable private archive/source evidence separately.
3. Use `pg_restore --no-owner --no-acl --exit-on-error --single-transaction` into
   that new database only. Never use `--clean`, `--create`, DROP/TRUNCATE or an
   existing live database as the destination. No restoration over live is permitted.
4. Compare all table counts and sorted row digests in UTC; validate FK/unique/check
   constraints, complete import ledger and all PDF references/hashes. Configure
   only an isolated Django process against the new DB/PDF root; disable mail/jobs
   and do not sign in real users. Verify health and migration consistency.
5. Record acceptance and preserve the environment. Any switch/rollback needs
   separate deployment approval and a fresh snapshot of intervening user changes.

New audit scripts deliberately pin the frozen Phase 10 fingerprint. Stop and review
a new approved baseline if live data changes; never modify records to make a
snapshot verifier pass. All `.phase10-*backups*.tmp` and `.phase11-restore-*.tmp`
directories are permanent private evidence despite the suffix, not cleanup targets.
