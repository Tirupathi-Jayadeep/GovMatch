# Core recruitment coverage

**Start with the [latest verification](core-recovery-2026-12-24.md) and [24 December operating report](core-monitoring-2026-12-24.md).** They supersede the earlier rehearsal findings, particularly the North Eastern Railway and Bank of Baroda access assessments. The results below preserve the initial audit and earlier implementation history.

## Stage 1 · 23 December 2026 · Before scope changes

The repository uses Django and PostgreSQL. The review covered registered scrapers, the HTTP and PDF clients, extraction, persistence, review, evaluator, discovery, alert and tracking paths, test fixtures, the research adapters, task scripts, Windows task history, local reports and read-only PostgreSQL aggregates. A named authority, a working page and an approved vacancy are distinct observations.

| Category and official routes | Discovery and actual local records | Evidence, matching, deadlines and updates | Initial status |
|---|---|---|---|
| UPSC [examinations](https://www.upsc.gov.in/active-examinations/) and [direct recruitment](https://www.upsc.gov.in/advertisements/) | No registered scraper. Two manual records, one approved. The active exam table and embedded advertisement data were readable with platform certificate trust. | Advertisement 15/2026 has a manually transcribed role, candidate checks, closing time and guide. The manual command cannot monitor exam pages or revisions. | Partial manual coverage. Automated coverage absent. |
| [SSC board](https://ssc.gov.in/home/notice-board) | Three pending records. Registered scraper disabled locally. Separate successful board report covered 80 of 757 rows. Public JSON returned data. | Attachment binding and board history exist. Phase XIV has code-specific withdrawals, cancellations and birth windows. Flat rules are unsafe. No approved opportunities. | Board observation verified for that window. End-to-end partial. |
| [Railway boards](https://www.rrcb.gov.in/rrbs.html) and [Bengaluru](https://rrb.indianrailways.gov.in/bengaluru) | Four pending RRCB records. Old scraper reads the homepage, accepts navigation and supplies a generic application link. RRCB, Chandigarh and Secunderabad failed transport during robots checks. Bengaluru linked to a public centralized page. | No verified automated CEN chain, post criteria, matching or deadlines. Railway and IBPS regional rural banks are separate. | Old implementation blocked. New portal requires verification. |
| [IBPS](https://www.ibps.in/), [SBI](https://sbi.bank.in/web/careers/current-openings) and [Bank of Baroda](https://bankofbaroda.bank.in/career/current-opportunities) | 55 pending IBPS records. Disabled local IBPS crawler. Its 15-cycle cap can miss homepage corrections. Homepage returned a CSA XVI corrigendum. Other banks lacked adapters and URL permissions. | Research verified specific vacancy revisions. No automatic post-specific eligibility, verified application window or candidate delivery demonstrated for those records. | IBPS partial. SBI and other direct bank adapters absent. |
| [APPSC](https://portal-psc.ap.gov.in/HomePages/RecruitmentNotifications) and [updates](https://portal-psc.ap.gov.in/) | No records or registered scraper. Research-only parsing. System trust retrieved both pages, including links to detailed notices. | No application evidence chain, matching, amendment alerts or deadline handling proven for APPSC. | Research verified for specific pages. Production adapter absent. |

### Cross-cutting findings

- All 41 Django ingestion runs concerned sources outside this scope. The latest local daily report marked SSC, RRB, IBPS and TNPSC disabled. The registered Windows task was Ready but its most recent scheduled result was 1. A separate successful local report cannot prove scheduled success.
- The generic extractor processes at most 25 pages and may copy one clause across posts. Notification has publication, deadline, closing time, PDF hash and revision links. It lacks a general evidence ledger for openings, fees, nationality, selection, physical criteria and exceptions. Existing manual approval flags alone cannot establish completeness.
- Approved current records feed profile discovery and explicit alert processing. Neither query initially limits new recommendations to these categories. Tracking, preparation, reminders and older saved decisions need continuity. Existing revisions can invalidate decisions and prompt update alerts, but generic same-URL changes were not automatically linked. No automatic cancellation can be inferred from disappearance.
- Baseline local database had 73 notices and 125 posts. The protected inventory contained 1,852 entries. This work uses isolated PostgreSQL tests and in-memory email. Monitoring probes use public listings, with TLS and robots validation. No claim of exhaustive recall or daily reliability.

## Stage 2 · Core configuration and source results

`GOVMATCH_RECRUITMENT_SCOPE=core` is the default. The [registry](../recruitment/core.py) declares five categories and eight feed identities. New identities separate the new retrieval contracts from disabled historical records. The [scrapers](../recruitment/ingestion/scrapers/core.py) supply listing-specific parsing. `GOVMATCH_CORE_SOURCES` can narrow that group, including an empty value to disable ingestion. Unknown core codes fail configuration. Existing `INGESTION_ENABLED_SOURCES` values, disabled rows, other authorities, local records and adapters remain available under explicit `extended` mode. No private configuration file was rewritten.

The figures below are bounded live checks on 23 December, not scheduled production results. A document can describe multiple roles, a correction or an expired process. “Staged” means saved in a disposable test transaction, re-read by file hash and confirmed pending. No success rate for eligibility extraction can be inferred from document counts.

| Category | Feed and official route | Observed evidence | Status and limits |
|---|---|---|---|
| UPSC | `UPSC_FEED` · [active exams](https://cms.upsc.gov.in/active-examinations/) and [advertisements](https://cms.upsc.gov.in/advertisements/) | Eight links found, two exam details lacked a recognized document. Zero new PDFs stored. | Listing partial. The www document host failed the client's robots check. The older reviewed Assistant Legislative Counsel record remains available. |
| SSC | `SSC_BOARD` · [notice board](https://ssc.gov.in/home/notice-board) | First 30 board rows inspected. Three documents staged. | Retrieval verified for this window. The existing deeper SSC monitor remains separate. Qualification mappings and post-specific cancellations still need reconciliation. |
| Railway | `RRB_CEN` · [Bengaluru](https://rrb.indianrailways.gov.in/bengaluru) | CEN category links present. The document route returned an HTTP 200 rejection page. | Blocked at document access. The adapter records public index routes and an explicit error. No repeated attempts to get around the rejection. |
| Railway | `RRC_NER` · [North Eastern Railway Recruitment Cell](https://ner.indianrailways.gov.in/offerings/vacancies/view/397) | First eight relevant sections, 20 links, 19 staged, one skipped by the document classifier. | Retrieval verified for sampled CEN and quota sections. Historical notices and results are present. No inference of nationwide NTPC, ALP, Technician or Group D completeness. |
| Banking | `IBPS_CRP` · [IBPS](https://www.ibps.in/) | Homepage plus first two linked cycles for each of PO, CSA, specialist officers and rural banks. 42 documents staged. | Bounded retrieval verified. Needs bank, region and category-level vacancy reconciliation. |
| Banking | `SBI` · [current openings](https://sbi.bank.in/web/careers/current-openings) | HTTP retrieval failed. No PDF verified. | Access failed. The direct PDF parser remains unverified on a successful live response. |
| Banking | `BOB` · [Bank of Baroda](https://bankofbaroda.bank.in/career/current-opportunities) | The first parser found no direct advertisements. The revised adapter reads public embedded careers data, follows eight distinct detail routes and excludes an agency procurement. Five unique documents staged. | Bounded retrieval verified. Different roles may share an advertisement. |
| APPSC | `APPSC` · [notices](https://portal-psc.ap.gov.in/HomePages/RecruitmentNotifications) and [web notes](https://portal-psc.ap.gov.in/) | First 25 notification-document links per route, including updates. 30 distinct documents staged. | Retrieval and one deadline revision verified. Group I–IV completeness remains unproven. |

The first live PostgreSQL rehearsal staged 75 documents. The follow-up for North Eastern Railway and Bank of Baroda staged 24. All 99 stayed pending. The earlier, unsuccessful Baroda parser result is superseded only for that bounded follow-up. No external messages were sent. Neither rehearsal inserted candidate opportunities into the working database.

## Stages 3 and 4 · Evidence, eligibility and discovery

- [Core extraction](../recruitment/ingestion/core_evidence.py) separates page text and identifies up to three passages per field with page numbers and offsets. It covers identifiers, application dates, vacancy terms, education, work, age, relaxations, citizenship, residence, certification, physical standards, selection, fees and revision language. Missing passages remain unknown. These are review aids. A keyword hit cannot assign a requirement to a post. The 200-page and configured text limits, unreadable scans, translations, complex tables and exceptions require review. Generic extractions keep a document placeholder.
- The [APPSC Group II detailed notice](https://psc.ap.gov.in/Documents/NotificationDocuments/Group_II_Detailed_Notification_37_2026.pdf) is 98 pages. Page 1 gives the original application window from 10 November to 11 December 2026 and a 1 July 2026 age reference. Codes 01 and 02 have six and 176 seats, age ranges 21–44 and 18–44, and distinct education clauses on pages 3 and 4. These two transcriptions are incomplete for the advertisement. The [extension](https://psc.ap.gov.in/Documents/NotificationDocuments/Group_II_Extenstion_Webnote_11122026.pdf) moved closing to 21 December at 23:59 IST. The original remains unchanged. Both deadlines have passed.
- The [IBPS CSA XVI corrigendum](https://www.ibps.in/wp-content/uploads/Corrigendum-CRP-CSA_XVI_23.12.2026.pdf) changes indicative vacancies. No new deadline or eligibility rule was inferred. The [Bank of Baroda notice](https://bankofbaroda.bank.in/-/media/Project/BOB/CountryWebsites/India/Career/2026/26-12/Advertisement-14-08.pdf) specifies offline receipt by 27 December and an application-time age ceiling. It also carries a distribution marking that requires confirmation. It is held for staff review. Neither case was released to candidates.
- [Publication checks](../recruitment/readiness.py) require original bytes, reproducible page text, matched quoted passages, individual routes and reviewed deadline and application information. Incomplete pinned versions are blocked. Offline application instructions still need a reviewed representation before release. A hash match establishes document identity only.
- The [shared scope filter](../recruitment/scope.py) governs new match processing and profile previews. It checks source identity and official host, and accommodates approved manual records from before source codes existed. The category selector preserves pagination and the existing service filter. Application links display only when available. A missing criterion remains a verification case. No salary threshold or new evaluator rule was introduced. Public archival browsing, saved and applied jobs, reminders and preparation links remain accessible.
- At audit time one approved core notice was present locally, UPSC 15/2026. Synthetic candidates exercised all five categories and correct ownership. No sweep of actual profiles was run. New source coverage is ahead of published candidate coverage.

## Stage 5 · Changes and daily monitoring

[Persistence](../recruitment/ingestion/persistence.py) preserves PDFs under distinct names, identifies duplicate snapshots and links changed versions at the same source URL. A reappearing historical version raises an error. A reviewed hash pair links the APPSC amendment across two URLs when the original has been ingested first. Run receipts retain timestamps, hashes, document IDs, parent links and changed terms for review. Missing clauses do not prove repeal. Arbitrary cross-URL amendments, split/merged role changes and silent withdrawals still need human reconciliation. A changed page, a disappearance or an inaccessible document never automatically cancels a role.

Existing publication logic supersedes approved ancestors, invalidates old decision hashes and makes a revision available to the explicit alert processor. It does not authorize a new candidate sweep. Existing preparation checks remain in place. General automatic withdrawal matching and evidence-based replacement of study resources across all five categories are pending.

The Windows task `GovMatch-Local-Daily-Ingestion` targets `scripts/daily_ingestion.py` daily at 21:00 IST under the local development interpreter. Its last observed scheduler result was 1. No new scheduled run was forced. `operations_status` reported `never_run` for all eight new feed codes on the working database. Daily operation remains unverified. The task can stage documents on its next run. It cannot publish or send email. The scheduler now respects disabled SSC monitoring. The aggregate last-success metric is scoped to configured feeds. Check the individual rows even when an aggregate success is recent. Blocked and partial runs remain visible and cause an unsuccessful command exit.

### Daily script rehearsal

Two manual executions of `scripts/daily_ingestion.py` used a fresh verification database, a temporary document directory, local copies of the existing SSC checkpoints and in-memory mail. The first run selected SSC and Bengaluru RRB. It staged three SSC documents, recorded the inaccessible RRB route and returned exit code 1. An SSC-only repeat returned 0, detected all three duplicates and added no records. Both SSC checks covered 80 of 757 rows and rechecked three PDFs. Three ingestion history rows were present and zero alerts were created. This is a retry and idempotence check. It does not establish recovery of Bengaluru document access or execution by Windows Task Scheduler. The three repeated SSC documents are excluded from the 99-document count.

### Operator checks

Run these from the source checkout with Django and PostgreSQL configured. The dry run reads public sources. The live rehearsal allocates an isolated PostgreSQL test database, uses temporary PDF storage and verifies actual recorded outcomes, including failures. Its test exit alone never certifies all portals. The test runner retains its allocated databases.

```powershell
python manage.py operations_status
python manage.py run_ingestion --dry-run
python manage.py run_ingestion --source APPSC --dry-run
python scripts/verify_postgres.py scripts.verify_core_live
Get-ScheduledTaskInfo -TaskName GovMatch-Local-Daily-Ingestion
```

When a source fails, inspect its recorded code and last successful run. Resolve transport, policy or layout problems before retrying the individual feed. Keep TLS hostname checks and robots controls enabled. The client uses the platform trust store, honors retry delays and limits transient retries. Do not treat denial as an empty result.

## Stage 6 · Verification and remaining work

| Check | Evidence |
|---|---|
| Full Django regression with opt-in scale | Initial 393-test run exposed one legacy manual SSC delivery failure. After the scope correction, the first 399-test run passed with one skip. A further full run after the final Railway and evidence refinements took 547.819 seconds. Of 399 tests, 398 passed and one Windows PDF symlink test skipped for unavailable privileges. The 5,000-post case used eight queries with a median of 2,191.6 ms. |
| Focused checks | Ten core and concurrency tests passed. The 58-test ingestion, monitoring and district run passed. The 21-test check included core publication evidence, the district checks and the UPSC journey. These runs overlap. |
| Temporary release | 424 files. Static collection, deployment checks and Django ASGI and WSGI startup passed under synthetic production settings. The packaged parity digest matched the working copy. The 32 private artifacts stayed outside the ZIP. |
| Live integration | Two isolated live runs completed in 302.901 and 240.835 seconds. The four final pinned documents were also rechecked directly for extraction and deadlines. |
| Retained tests | All 56 pytest tests passed, including the Django runtime boundary and verification assets. |
| Eligibility | All 1,271 comparisons across 31 profile variants matched the prior differential report, SHA-256 `7d8d75adf3e6cda24e332ce1523d0cd3556d72c5407a10d99e133848bf5dfc45`. No new differences. The baseline still has 1,145 differences including 277 verdict differences. |
| Protected assets | Strict integrity verified 100 original entries and four working versions. The independent 1,852-file inventory matched, including SQLite and the original PDFs. |
| Working PostgreSQL | Read-only aggregate fingerprint remained `41233444a5103d92141c9704f47174cfbf62448be9c17e81698f04c834be4cbf` across 26 tables, 1,175 rows, 73 notices and 125 posts. No schema change or migration. |
| Local operations | Django system and migration checks, maintained-code Ruff and whitespace checks passed. The local development server was reloaded, health returned ok and public listings returned HTTP 200. No deployment or real email. |

### Recommended priorities

1. Verify the next scheduled execution and compare each source receipt with the prior observation. Confirm authorized document access for UPSC, Bengaluru RRB and SBI. Keep failures distinct from empty listings.
2. Finish role-level verification and official application instructions on current opportunities. Reconcile APPSC exceptions and remaining post codes, IBPS vacancy annexures, SSC cancellations and railway CEN attachments.
3. Expand evidence-backed version links, including amendments arriving before their parent, and verify affected-profile and resource changes on each family. Extend bounded pages only after validating recall and access policies. Keep the wider catalogue preserved until this core is reliable.
