# Production readiness evidence and gaps

15 December 2026 · 3b1cc53 · **Not ready for public deployment**

This assessment supersedes the earlier readiness opinion while preserving the earlier evidence. The [architecture](current-state-assessment.md) shows why an intact import and green automated checks can coexist with unsafe lifecycle transitions. R numbers refer to the [technical risk register](technical-risk-register.md). Only documentation was changed.

## Fresh evidence

The checkout started clean on django-migration at 3b1cc533b616038c6315592fb768345adc17518c. No Git remote was configured. The local environment is development with debug enabled, console email, no configured Google credential pair and a PostgreSQL role able to create databases. Those are local observations. No production environment was observed.

| Verification | Actual result | Scope |
|---|---|---|
| scripts.audit_postmigration.audit() called in memory | Passed with private read permission | Rechecked the Phase 10 snapshot, typed mappings, ledger, FK identities, archive, pending state, PDF comparisons and artifact manifest. Did not regenerate Phase 11 evidence. |
| manage.py check, makemigrations --check --dry-run, migrate --check | Zero issues, no model changes, no pending migrations | No live migration executed |
| scripts/verify_postgres.py | 261 run, 260 passed, one skip, exit 0 | 141.369s in fresh retained DB govmatch_verify_02d44bb6ce5f49b8b0a77e880d155334. The suite has a Windows symlink privilege skip. Includes extraction fallback comparison and controlled auth. |
| python -m pytest tests/ -q | 42 passed | Retained reference and packaging contracts |
| scripts/evaluate_eligibility_parity.py | 744 golden + 527 supplemental = 1,271 with zero mismatches | Three golden notices and 31 candidate variants, plus supplemental comparisons. Rule continuity only. |
| python -m ruff check manage.py config accounts eligibility recruitment notifications scripts | Passed | Maintained code and scripts |
| python -m pip check | **Failed** | Inherited Selenium 4.35.0 requires typing_extensions ~=4.14.0, installed 4.16.0. Selenium is absent from the declared runtime. A clean target build remains necessary. |

Commands used the existing .phase9-env.tmp interpreter. Restricted Windows permissions initially denied private PDF access and temporary fixtures. First PostgreSQL attempt recorded 3 failures and 128 errors, with temporary access errors, in retained govmatch_verify_49393644baae4f5abc6349c11c7eff91. First pytest attempt had 40 passes and two fixture errors. The same checks with normal file access completed as above. No test changes. No claim that every initial error was individually diagnosed. The earlier 258-pass estimate is out of date.

### Reconciliation and readiness of content

The PostgreSQL snapshot digest remains
`78c13e9653ff31b4c7e855152bddf9c22d31b3b08c297e736033075d61ab4041`.
All mapped active payloads and ledger references matched. The audit checked validated constraints and public index validity, not whether each possible business rule has a constraint.

| Domain | Active | Archived |
|---|---:|---:|
| Users | 2 | 0 |
| Sessions | 0 | 6 |
| Profiles | 1 | 1 |
| Sources | 8 | 0 |
| Notices | 64 | 2 |
| Posts | 107 | 34 |
| Decisions | 107 | 175 |
| Alerts | 0 | 28 |
| **Total** | **289** | **246** |

535 domain rows plus a separate schema evidence entry explain the 536 ledger rows. Archive breakdown follows the [reconciliation](../django-phase10-reconciliation.md) and the revalidated ledger. The separate archive retained its bytes and modification times during verification. All 100 protected artifacts verified with none unavailable. All 31 mapped PDFs matched their source and passed local validation. No archive reactivation or real authentication was performed.

Read-only ORM aggregates additionally found both users active and verified, zero staff, zero enabled source rows, 64 pending notices, **53 unknown deadlines**, **nine without posts**, and no repeated exact source/URL pair. The [prior per-notice review](../django-phase11-recruitment-review.md) identifies four groups by normalized URL. Exact and normalized equality are different tests. The eleven known deadlines were previously assessed as expired. Current external links and extensions were not retested. All 107 posts have null confidence. Of these, 86 have needs_review set and 21 do not. All 107 decision input hashes are empty. These are observed states, not permission to populate missing values.

## Release decisions

| Area | Evidence available | Missing acceptance or release condition |
|---|---|---|
| Accounts R1–R2 | Controlled login, legacy encoding, logout, session checks, OTP restrictions, OAuth mocks and ownership tests | Credential binding on repeated registration, fresh authorization for sensitive settings and independent operator and real-owner sign-in acceptance |
| Publication R3–R5 | Pending records filtered from public listing/search, role-checked review, private paths, prior dashboard regression | Uniform approval on manual adds and changes, complete queue, reliable revision identity, document-by-document human decisions. A valid URL or hash does not verify eligibility. |
| Decisions R6 | Deterministic checks and preserved historical payloads | Protection before first recheck, authorized retention/deletion policy, independent rules validation and historical traceability |
| Background R7–R9 | Management commands, source lock, alert claims, retry evidence, no startup scheduler | Provider acceptance, job ownership, stale match suppression, capacity, job progress and failure alarms before any automation |
| Security and release R10 | Production branch checks host/secret/debug, SMTP encryption and remote DB encryption. Secure cookies, redirects, CSRF middleware and trusted-origin parser, CSP and private cache headers exist. Production logging limits exception details. | Actual secrets, least privilege, proxy client addresses, host rejection, HTTPS chain/renewal, secure cookies and headers on real host, real static/private separation, locked dependencies, remote CI. CSP permits inline styles. No claim of complete XSS coverage. |
| Restore and monitoring R11 | [Phase 11 local restore](../django-phase11-restore.json) compared 22 tables and 31 PDF copies. Health reports DB connectivity. | Off-host encrypted recovery with grants and files, measurable loss/time limits, alert routing and rollback rehearsal |
| Load and storage R8, R12 | Query-count tests, bounded listing pages, file validation and indexed FKs | No representative traffic, concurrency, disk consumption, queue drain, latency or memory baseline. No proven production scale. |

The [prior synthetic deployment checks](../django-phase11-final-audit.md), static collection, package build, live URL probes and restore drill were **not repeated**. No remote CI, production credentials, provider delivery, browser login as a migrated user, external TLS, fresh real source ingestion, production vulnerability assessment or production restore was verified. Use the [manual procedures](../django-phase11-manual-verification.md) and [deployment checklist](../django-phase11-deployment-checklist.md) only after incorporating the gates below and in the roadmap.

## Performance evidence and unknowns

- recruitment/test_management.py test_query_efficiency asserts four queries for list, two for detail, one for post and three for JSON with ten additional notices and three posts each. eligibility/test_integration.py asserts five for authenticated history across 23 results, 20 per page. These passed in the suite. They bound selected N+1 regressions, not rows read, latency or memory.
- Paginating parents does not bound children. Search joins titles and posts with substring predicates and DISTINCT, plus count/order and offset. The actual catalog has zero approved notices. A live empty search would be a misleading benchmark.
- For P matched profiles and J approved current posts the matching loop invokes P × J pair transactions before inner filtering. Date changes invalidate fingerprints. A shared post and notification can serialize otherwise independent users. Bulk recheck runs in a request with per-pair commits. No throughput projection is justified.
- Private PDF serving can read up to 50 MiB plus one byte and traverse parsed objects per request. Native parser allocations and simultaneous requests are unmeasured. Ingestion can refetch robots policies through fresh clients. Disabled sources give no operational success-rate sample.
- Use only synthetic or approved de-identified staging data. Vary profile count, jobs per notice, deadline skew, common and rare searches, deep pages, concurrent rechecks and PDF size independently. Record query counts, plans with buffers, p50/p95/p99, lock waits, connections, peak RSS, per-job duration, retries and backlog age. Compare identical fixtures and deployment builds before and after each change. Agree capacity, latency, recovery and freshness targets with operators first. No invented pass thresholds.
