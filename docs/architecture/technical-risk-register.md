# Technical risk register

15 December 2026 · Baseline 3b1cc53. File paths are repository-relative. Evidence describes source inspection or [fresh observations](production-readiness-gap-analysis.md). Consequences are prospective unless explicitly observed. No incident or exploitation is alleged. Controls below are recommendations requiring approval. Linked technical references explain methods, not GovMatch test results.

**Priority and effort.** P0 blocks public launch. P1 is important for reliable operation, with explicit activation gates below. P2 is a measured optimization or maintainability change. P3 is conditional. S is a localized change, M spans several paths or a migration, L requires cross-domain data or operational coordination. These are relative estimates without a schedule.

## R1 · Local registration and credential ownership
**P0 · M · Required before registration or public launch · Accounts**

Evidence and cause — accounts/views.py register_view validates a password but only stores it when creating a user. An existing unverified active user receives another registration challenge. verify_otp_view verifies the row and logs in without establishing which registration supplied its password. challenges.py binds purpose and target, not a registration generation. The Google path explicitly discards unverified credentials. Both migrated users are already verified. This is a prospective risk to new users.

Decision — require a verified owner to establish the password before activation using a short-lived, single-use enrollment bound to that flow. Serialize completion, expire superseded challenges and keep existing verified identities unchanged. The benefit is a clear ownership boundary. Cost is an extra step and state cleanup. An alternative is a pending signup holding a password hash bound to a unique challenge, promoted atomically on verification. This preserves one form but complicates competing attempts and retention. Simply replacing a password on every unauthenticated retry introduces another race.

Dependency and acceptance — approve enrollment UX and stale signup policy. On isolated accounts cover first registration, interrupted and competing attempts, cooldown, expiry, wrong purpose, replay, concurrent completion and OAuth linking. Only the owner-confirmed credential may work. Preserve neutral public responses, rate limits and verified account data. No real password changes. See [OWASP authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html).

## R2 · Sensitive account changes
**P0 · M · Required before self-service launch · Accounts**

Evidence and cause — request_email_change_view validates the new mailbox, toggle_2fa_view toggles directly and delete_account_view accepts confirmation text. change_password_view checks the current password only if one is usable. A valid session alone is insufficient evidence of fresh owner consent for these operations. CSRF checks address a different threat. Staff also use this account system.

Decision — require recent, action-bound confirmation using an existing trusted factor, including a provider path for passwordless users. Verify the new mailbox separately, notify the previous address, revoke other sessions where appropriate and require stronger verification for staff. Alternative is operator-assisted recovery with sensitive changes disabled, simpler but labor-intensive. Risks include lockout, stale proof reuse and shared OTP-slot interference.

Dependency and acceptance — agree recovery and factor policies with R1. Test stale sessions, missing credentials, wrong action, timeout, concurrent revocation, provider-only accounts and denial without mutation. Confirm a safe recovery route. [OWASP recommends current credentials for sensitive changes](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html#require-re-authentication-for-sensitive-features).

## R3 · Publication authority is path dependent
**P0 · M–L · Required before catalog writes or launch · Recruitment**

Evidence and cause — recruitment/models.py and migration 0002 default review_state to approved and is_current to true. NotificationAdmin makes those fields read-only and save_model calls the normal save. An add does not have to enter publish_notification. PostAdmin and inline changes do not inherently invalidate approval. The scraper and importer explicitly set pending. All 64 imported rows are still pending. No live manual addition was attempted.

Decision — default new rows to pending, route all publication through a permission-checked service, invalidate approval for material changes or use a draft revision, and record actor, evidence and decision in the same transaction. Include current-state/version checks on approval and rejection. Today review_notification logs after the publication transaction. Use consistent lock ordering for admin inline and service changes. Alternative is immutable published versions with draft copies, better continuity but more storage and migration work. A pending reset can temporarily hide valid content.

Dependency and acceptance — clarify separate author/reviewer powers and preserve existing decisions explicitly. Exercise add-only, edit-only, publish-only, inline, import and scraper paths. Verify anonymous HTML/JSON/detail/PDF, dashboard and mail remain gated until explicit approval. Test competing edits and decisions, rollback on audit failure and unchanged historical rows. [Django model validation](https://docs.djangoproject.com/en/5.2/ref/models/instances/#validating-objects) is distinct from saving.

## R4 · Review queue and extraction evidence
**P1 · M · Required before publishing affected records · Recruitment and reviewers**

Evidence and cause — recruitment/views.py review_queue slices notices to 20 without notice pagination and selects flagged or low-confidence posts. Publication requires every post high and cleared. Twenty-one null-confidence posts are unflagged. Nine notices have no posts. Admin offers another route, but its review controls depend on scraper origin. ingestion/pdf.py stops at 25 pages. extractor.py searches local windows then global text. scripts/evaluate_golden_set.py counts non-null labels and assigns the same fraction to three metrics without predictions.

Decision — derive queue membership from publication prerequisites and paginate both lists. Surface missing evidence, truncation, scanned pages, inferred dates and field-level page/clause provenance. Require documented human checks for each vacancy. Create a separate adjudicated holdout across sources, multi-role documents and amendments. Match roles before scoring fields, report unmatched roles, abstentions, false positives, precision and recall by field and source. Keep frozen parity fixtures unchanged. Alternative is manual-only structured entry with second review, slower but appropriate for ambiguous scans. OCR or learned extraction adds cost and needs independent evidence.

Dependency and acceptance — reviewers and an annotation rubric. Prove every pending object is discoverable exactly once across pages, check all 64 against the [review inventory](../django-phase11-recruitment-review.md), and verify deliberately incorrect predictions change metrics. No automatic confidence promotion. See [classification metrics](https://scikit-learn.org/stable/modules/model_evaluation.html#classification-metrics), with no new library required.

## R5 · Discovery identity and supersession
**P1 · M · Required before recurring ingestion or publishing ambiguous revisions · Recruitment**

Evidence and cause — runner.run_source marks URLs seen before processing succeeds. persistence.persist_item also treats equal source/title/content as duplicate, even when deadline or application URL changed. With no PDF the content hash is title-derived. Conversely the same source and URL imply a predecessor and publication retires same-URL approvals. A reused landing page is weak evidence of identity. The snapshot has normalized candidates but no repeated exact source/URL pairs.

Decision — distinguish fetch deduplication, content identity and authority-issued recruitment cycle. Store observed metadata changes as pending candidates and require explicit lineage before retiring older approvals. Enforce one current published revision per confirmed cycle with a conditional uniqueness constraint. Alternative is manual lineage only, safe at low volume but labor-intensive. Avoid unique URL as a shortcut. False merges can hide jobs, while conservative separation increases review work.

Dependency and acceptance — define cycle keys per source and handle unknowns without inventing identifiers. Replay unchanged PDF with new deadline, different notices on one page, mirrored URLs, failed first fetch, withdrawal, out-of-order revisions and concurrent approvals. Verify no unrelated retirement. [PostgreSQL constraints](https://www.postgresql.org/docs/17/ddl-constraints.html) support enforcing validated invariants.

## R6 · Evaluation history can be overwritten
**P0 · L · Required before rechecking migrated data or opening evaluated recruitment · Eligibility**

Evidence and cause — eligibility/models.py stores one profile/post row. services.evaluate_for_user updates that row. track_post, dashboard.recheck and notifications.services can invoke it. All 107 imported rows have blank input_hash, immediately stale once considered. Tracking fields survive but earlier verdict evidence can be replaced. The ledger is a fingerprint, not a replayable decision. Current notice/profile fields may differ from historical facts. Cascades can remove corresponding results.

Decision — separate latest tracking from an append-only decision record with rule release, effective date, criteria version, minimal necessary normalized facts, checks, clause and source digest. Preserve imported evidence verbatim with unknown provenance labeled. Never reconstruct it by running new rules. Define lawful retention, access and deletion before snapshotting sensitive data. Alternative is a protected legacy baseline plus mutable latest result, cheaper but unable to explain later changes. Cryptographic hashes alone cannot reproduce missing inputs.

Dependency and acceptance — domain owner and privacy sign-off. Preserve all 107 originals before any new decision. Recheck synthetic profile, date and rule revisions under concurrent tracking changes. Prove old evidence unchanged, current selection deterministic and application fields preserved. Exercise deletion policy, birthdays, leap days, category relaxations, missing fields and cancellations against independently reviewed examples in addition to all parity comparisons.

## R7 · Identity mail and recruitment mail have different failure guarantees
**P1 · M · Required before depending on email · Accounts and operations**

Evidence and cause — registration and forgot_password_view can send while inside atomic blocks. accounts/email.py returns False on failure and callers can still indicate dispatch. A slow SMTP server extends locks. Alert delivery instead commits claims first, but _email_allowed checks notice/post version and preferences without confirming the latest profile verdict for match mail. A changed profile may make a queued verdict stale. An SMTP timeout does not prove rejection.

Decision — move immediate identity delivery after commit with a neutral resend path and failure metrics. Never persist plaintext challenges in a generic queue. For alerts retain claims, validate the current qualifying owned decision at send time and keep ambiguous claims quarantined. Alternative is a durable encrypted identity outbox with expiry and provider idempotency. It improves crash recovery but adds secret handling and duplicate risks. Post-commit callbacks alone can be lost on process failure.

Dependency and acceptance — approved mail provider, retention and redacted operator evidence. Mock rollback, timeout, duplicate workers, changed profile, opt-out and accepted-but-unacknowledged delivery. Require evidence before retry. See [Django commit callbacks](https://docs.djangoproject.com/en/5.2/topics/db/transactions/#performing-actions-after-commit) and [transactional outbox trade-offs](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html).

## R8 · Matching work and contention
**P1 · M–L · Before unattended jobs or high-volume rechecks · Eligibility**

Evidence and cause — notifications/services.py scans the Cartesian product, repeats locks inside evaluate_for_user and writes notification_seen_hash even for unchanged pairs. The date participates in every fingerprint. dashboard.recheck performs many independent commits synchronously. Partial progress and long request duration are possible. No production latency was measured.

Decision — bound work per invocation, checkpoint by stable IDs, process changes plus scheduled date transitions, avoid unchanged updates and retain a reconciliation sweep. Use existing locks for contested transitions and version checks for slow human edits. Keep commands initially. Alternative is broker-backed workers, which improve isolation and scheduling but multiply retries and database contention without reducing pair count.

Dependency and acceptance — R6, a defined freshness target and representative fixtures. Compare incremental output with an exhaustive run including midnight, expiry, corrections and changed profiles. Interrupt and resume, compare event keys, lock waits, transaction counts and peak memory. [PostgreSQL SKIP LOCKED](https://www.postgresql.org/docs/17/sql-select.html#SQL-FOR-UPDATE-SHARE) is appropriate for independent work claims, not a complete consistency scan.

## R9 · Ingestion recovery and PDF lifecycle
**P1 · M · Required before regular ingestion or unbounded PDF traffic · Recruitment and operations**

Evidence and cause — robots state, timing and request counters belong to each HTTP client. The runner creates another client per PDF. A crash can leave running records or orphan files. NotificationAdmin writes a UUID file before DB success. Serving parses every approved PDF in the request process. File size alone does not bound parser CPU or native memory.

Decision — share source budgets across document requests, apply bounded backoff and respect host policy. Record failure stage and stale-run resolution. Maintain immutable file digests, reconcile missing/unreferenced objects without automatic deletion, and isolate parsing with time/memory limits. Keep authorization and integrity checks even if expensive scans move off the request. Alternative is capped synchronous parsing with proxy concurrency controls, easier but more worker exposure.

Dependency and acceptance — controlled storage ACLs and test documents. Simulate parser failures, transaction aborts, crash-after-write, repeated hosts and file replacement. Measure resource use and confirm denied paths, symlinks and active content stay blocked. [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) supports layered validation and segregated storage.

## R10 · Release environment and trust boundaries
**P0 · M · Required before public traffic · Deployment owner**

Evidence and cause — local debug and CREATEDB are development choices. Runtime requirements have version ranges, pip check failed locally and remote CI is unverified. Production defaults to DB sslmode require for remote connections. config/settings.py fixes CONN_MAX_AGE at 60 even though the earlier checklist favors ASGI. Trusted proxy behavior depends on actual routing.

Decision — use a clean reviewed build with pinned, hashed dependencies, dependency advisory checks and remote CI on the target stack. Separate runtime and migration roles. Verify remote DB certificates and hostname, trusted client IP, private media ACLs, sanitized logs, static collection, TLS and provider callbacks. For ASGI disable persistent Django connections and budget backend connections. Alternative is a tested synchronous WSGI deployment with bounded workers and tuned connection lifetime, simpler for synchronous views but requires its own proxy tests. Avoid double pooling and never expose worker ports.

Dependency and acceptance — operator credentials and staging. Require clean pip check, CI results, production checks, wrong-host certificate refusal, denied DDL, valid cookies/CSRF and load-tested connection limits. [Django database guidance](https://docs.djangoproject.com/en/5.2/ref/databases/#persistent-connections), [libpq certificate verification](https://www.postgresql.org/docs/17/libpq-ssl.html), [repeatable installs](https://pip.pypa.io/en/stable/topics/repeatable-installs/) and [deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).

## R11 · Operational detection and recovery
**P0 · M–L · Required before accepting real user writes · Operations**

Evidence and cause — config/urls.py health probes SQL, config/logging.py filters events and commands emit summaries. None proves jobs ran, mail drained or off-site recovery works. The strict snapshot audit and local restore are historical controls. Multiple retained verification databases and expired throttle keys require capacity planning.

Decision — define owners, recovery point/time targets and rollback authority. Restore encrypted off-site DB, roles and corresponding PDF inventory into isolation. Verify the private archive separately. Monitor latency, traffic, errors, saturation, lock waits, failed ingestion, last success, oldest pending/sending mail, file failures, storage and backup age. Use stable event codes and opaque correlation IDs. Exclude credentials and candidate content. Approve retention and cleanup separately. Alternative is managed point-in-time recovery for tighter loss targets, with extra cost and separate media recovery.

Dependency and acceptance — production-equivalent environment and alert recipients. Time a restore and rollback, reconcile counts, FK and file digests, stop a test worker and verify alert delivery and ownership. [Google SRE monitoring](https://sre.google/sre-book/monitoring-distributed-systems/) and [PostgreSQL recovery](https://www.postgresql.org/docs/17/continuous-archiving.html).

## R12 · Search and data growth
**P2 · M · No, unless capacity tests fail · Database**

Evidence and cause — joined substring search, DISTINCT, full counts and offset pages can grow expensive. No active workload demonstrates a slow query. Select and prefetch already avoid several N+1 patterns.

Decision — benchmark actual ORM SQL, consider an EXISTS post filter, narrow columns, expression-compatible trigram indexes and stable cursor pagination only if plans warrant them. Alternative is keeping exact page numbers and existing indexes at small scale. Trigrams consume storage and write capacity, cursors change navigation. Avoid caching private results. A public cache would require immediate publication invalidation.

Dependency and acceptance — staging data, extension approval and query plans. Compare cold/warm plans, writes, rare/common terms, null dates, ties and page continuity against the same baseline. [PostgreSQL trigram indexes](https://www.postgresql.org/docs/17/pgtrgm.html#PGTRGM-INDEX).

## R13 · Domain boundaries and database safeguards
**P2 · M · No beyond the specific P0 controls · Maintainers**

Evidence and cause — accounts/views.py combines HTTP, provider handling and transactions. Publication sits in ingestion. Alert versioning reconstructs evaluator inputs separately. Some model validation is absent from database constraints. Null relationships and repeated visibility conditions have distinct historical meanings.

Decision — extract named enrollment and publication operations plus shared query policies for discovery, historical access and preview. Reuse typed input conversion. Audit existing rows before adding checks for date and age ordering or normalized identity uniqueness. Keep intentional nullable relationships. Alternative is a repository per model, which can isolate storage but hides useful ORM composition and adds maintenance. Avoid a broad rewrite.

Dependency and acceptance — approved domain invariants and staged migrations. Exercise service, admin, bulk and direct constraint tests in isolated PostgreSQL, ownership matrix, query counts and parity. [Fowler on starting with a monolith](https://martinfowler.com/bliki/MonolithFirst.html) informs the trade-off, not a requirement.

## R14 · Rule extensibility
**P2 · M · No beyond R6 · Domain owner**

Evidence and cause — evaluator.py embeds ladders and category policies. services.py uses a literal rule version. A future policy change could be indistinguishable from input changes.

Decision — keep deterministic Python checks, give releases explicit identifiers and effective dates, retain explanations and require cited policy examples and differential review. Alternative is a configurable rule language, allowing delegated changes but requiring validation, governance and a second execution model. Risk is diverging from approved behavior.

Dependency and acceptance — R6 and signed rule sources. Freeze inputs, dates and versions, replay old and new cases and require explicit review for every difference.

## R15 · Optional infrastructure
**P3 · L · No · Architecture owner**

Evidence and cause — no production throughput or multi-service tracing need has been measured. Matching, PDFs and email have different resource profiles.

Decision — keep one deployable application and separate command processes. If measured queue lag or failure isolation demands it, trial one dedicated worker with idempotent claims and trace correlation. Alternative is a broker and distributed tracing, higher independent scaling potential with greater recovery and operational cost. Splitting databases would sacrifice simple atomic writes.

Dependency and acceptance — R8 and R11 metrics. Demonstrate better drain time and failure isolation against the same load, bounded duplicates, predictable costs and reversible fallback before adoption.
