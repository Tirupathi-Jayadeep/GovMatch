# Candidate discovery and verification plan

## Dated work and publication dates • 23 December 2026

Version 7 adds an optional duration filter on [Jobs for my profile](http://127.0.0.1:8000/dashboard/discover/). The default still includes all current reviewed jobs. The filter requires dated work covering a comparable route, including its nested minimum if one is specified. The preview preserves the selected profile and filter across pages. It writes no decisions. The existing decisions use their earlier rule version until rechecked. A previously saved result can therefore be stale.

For scoped routes, merge adjacent and overlapping dates for each requirement separately. Round each continuous span down to complete calendar months. Exclude today, omit internships and cap credit at an explicitly reviewed inclusive `experience_cutoff` when provided. Do not substitute an age, education or closing date. If the anniversary day is missing, the short month must end before credit is granted. Disjoint partial months can undercount credited service. The UPSC counsel rule retains its own degree, closing-day and credit restrictions. A duration match does not establish age, specialization, production responsibilities, nationality or documentary evidence. Unknown timelines and free-text totals do not satisfy this filter. The filter does not change alert preferences or automatically exclude candidates.

The archived [APCRDA comparison](ap-corroboration.md) used a fictional birth date of 1 February 1995 and ongoing front-end work from 1 January 2021. The two duration matches were Front-End Engineer and Junior Full Stack Engineer. Both remained conditional. The latter displays an age warning. Five published roles have distinct skill paragraphs tied to the PDF and extracted-text digests. All seven technology roles show the onsite and immediate start terms. No cross-post skill inference is used.

Publication checks use the Indian calendar date. Future-dated records wait for review. An already approved record dated in the future is excluded from public listing and discovery, new tracking and evaluations, preparation resources and delivery. An absent publication date keeps the existing review policy. Existing owned history is retained. Tests exercised the second before midnight, midnight and a queued reminder following postponement.

The full run following the experience changes passed 379 of 382 tests with three skips. Following publication changes a separate run passed 192 of 195 with three skips. The final role and discovery replay passed 16 of 16. The local server health check passed and the public Front-End Engineer page displayed the expected technology alternatives. These runs overlap. All message tests stayed isolated.

## Preparation after applying • 23 December 2026

From Applied jobs, open Preparation materials. Each link resolves to an owned tracking record. Only applied records display the material. Closing the application window preserves preparation access. A cancellation, replacement, pending review, change to a notice or sibling post, or unreviewed edit to a resource hides its dependent plan. Recruitment migration 0008 establishes a baseline for previously verified fields. It cannot detect changes made before migration. The receipt does not monitor remote PDF replacements.

For [APCRDA 12/2026](https://crda.ap.gov.in/apcrdacommuni/Media/APCRDADOCS/Careers/Notifications/91de08f8e465432e918084c5ede5e617.pdf), page 1 supplies four selection stages worth 20, 30, 30 and 20 marks. Pages 2–5 supply role-specific duties and skills. GovMatch adds a separate practice suggestion for each role. [APCRDA 13/2026](https://crda.ap.gov.in/apcrdacommuni/Media/APCRDADOCS/Careers/Notifications/4f787ab342674eae9b03df612bdfef11.pdf) and [UPSC counsel](counsel-benchmark.md) have editorial checklists linked to the page for each step. These documents have no separately verified syllabus in the local catalogue. Other recruitments require their own review.

The local database returned seven selection plans and two checklists after correcting the legacy UPSC source identity. The archived APCRDA replay and fictional counsel journey cover the role links, withdrawal after edits and source mismatches. All 96 notification, discovery and contract tests passed before adding the inline plans. The final 12 focused tests covering the plans and preparation alerts passed. The expanded 17-test isolated delivery rehearsal passed with a local receiver. No candidate worker was started against the working database.

## Staff review and revisions • 23 December 2026

The full PostgreSQL run completed 371 tests in 254 seconds with 368 passes, three skips and no failures. Separate runs checked the final changes to delivery (12 passes) and the SSC filters and reconciliation counts (17 passes). Ruff and whitespace checks passed. The verification runner preserves its local test databases.

The [new clause maps](ssc-qualification-recovery.md) cover all 291 remaining linked descriptions. Twenty require interpretation. The [monitor](ssc-board-watch.md) recovered after a transport failure and the [isolated delivery rehearsal](candidate-alert-operations.md) measured one synthetic revision through loopback acceptance. Thirty focused SSC and eligibility tests passed. Official publication to candidate receipt remains unmeasured.

## SSC recovery and application scale • 22 December 2026

[Qualification evidence](ssc-qualification-recovery.md) supersedes the earlier SSC counts. The staff queue now exposes historical source text, status, linked PDFs and discrepancies. No SSC jobs were published. The [Chittoor comparison](ap-corroboration.md) displays both derived ages in staff preview and keeps the cutoff unset. [Performance measurements](discovery-scale.md) document the new two-pass discovery query and its limits. The latest focused 21-test run passed, including the complete local evidence inventory. Earlier runs tested HTTP controls, discovery and the 5,000-post benchmark.

## Working positive example • 22 December 2026

The combined regression across accounts, eligibility, recruitment and notifications ran 335 tests in 366.8 seconds. 334 passed and one skipped. Later targeted checks separately exercised weekly scan timing, all ten SSC evidence receipts and loopback delivery with the counsel vacancy. These runs overlap and should not be added together. The PostgreSQL test runner retains its isolated databases.

Accounts migration 0008 and rule version 6 add optional legal qualifications, Indian citizenship and documented service. The [UPSC benchmark](counsel-benchmark.md) explains when a candidate can meet the standard route on declared evidence. Local notice 67 and post 142 now join 68 and 69. A fictional candidate produced one positive and eight conditional screens. Each of the nine posts has a preparation guide. Twenty seats are advertised. [Historical triage](legacy-triage.md) separates 64 imported records from six [pending district packets](district-recovery.md). The [board monitor](ssc-board-watch.md) has a complete 753-row baseline. The [candidate cycle](candidate-alert-operations.md) passed local SMTP tests, including a refusal. It is separate from scheduled ingestion. No live delivery has been enabled.

## Local conditional discovery • 22 December 2026

Combined isolated PostgreSQL regression for accounts, eligibility, recruitment and notifications ran 321 tests in 257 seconds. 320 passed and one skipped. Ruff, whitespace checks and the migration consistency check passed. The runner retains its isolated verification database.

The [issuer's careers table](https://crda.ap.gov.in/APCRDAV2/Views/Careers_View.aspx) and both PDFs below were independently checked against the local records. Page one confirms seat counts. Technology sections 1–7 identify essential experience. The legal position requires a record of cases. Confirm work duties, degree equivalence, age cutoffs, concessions and subsequent amendments with APCRDA.

The one-time local command `check_apcrda_december` re-fetched the listing and PDFs and matched the reviewed hashes, roles, vacancies, age maxima, experience, application URL and deadlines. A rehearsal rolled back before `--apply-local` made notices 68 and 69 available in local discovery. It expects original pending records and refuses changed or previously approved data. No recurring approval is configured.

71 notices remain pending. An unsaved B.Tech IT profile with two years of experience received eight conditional results. Each role has a version-bound preparation reference. The legal document describes responsibilities and case evidence. No separate syllabus was inferred. The archived replay tests an altered salary, rollback, discovery, repeat alerts, tracking and the junior role's section 6 link. It caught a timezone representation mismatch, fixed by reloading the saved notice before binding resources.

Rule version 5 compares degrees and branches inside each route, checks inclusive birth windows and reports explicit category windows separately. Try `python manage.py preview_ssc_routes SR10326 --dob 2001-01-01 --experience "2 years"` for a historical example. Domicile, qualification dates and additional concessions require evidence.

The Windows task returned zero. Eight AP sources yielded eight duplicates and no errors. The [SSC board watch](ssc-board-watch.md) separately compared 80 of 753 rows and three selected PDFs. No changes were seen in this interval. Notification tests cover reminders, refused mail, retry, amendments, cancellation, stale evidence and deleted history in memory. The new amendment identifier may reissue an alert on installations with historical amendments. Real provider delivery, unattended reliability and broad Central coverage remain unverified.

## Local monitoring and publication review • 22 December 2026

Seven APCRDA technology roles now compare date intervals for relevant professional service, with separate technical leadership and automation checks. The optional profile form accepts up to 30 periods. Overlap counts once per requirement. Internships are excluded when explicitly barred and otherwise separated for review. Duration uses completed months through today. Confirm duties and any employer-specific cutoff before making a decision. The original summary field remains available. Accounts migration 0007 and the hash-checked scope refresh were applied to local development.

Seven district adapters joined APCRDA. The working database received six pending leads from Chittoor, Kakinada, Annamayya, Tirupati, Kurnool and Krishna. Palnadu returned one excluded row. District display dates remain separate from application dates. Each listing retains related document links for review. Extraction of individual district roles, engagement type and application terms is outstanding. An explicit empty portal and a portal with only excluded entries have distinct recorded outcomes. Malformed listings fail.

Windows task `GovMatch-Local-Daily-Ingestion` runs at 21:00 India time under the signed-in user with limited privileges. Local PostgreSQL, the project folder and its .roadmap-clean-20261216-no-pip.tmp Python environment must be available. It stages notices only. A manual invocation through Task Scheduler returned zero, found the eight previously stored documents and created no duplicates. This does not establish unattended uptime. Check `logs/daily-status.json`, `python manage.py operations_status` and Task Scheduler's last result. Disable the named task in Task Scheduler to pause it. No email delivery or publication task is installed.

Use `python manage.py reconcile_ssc_evidence --verify-live` to compare five official PDFs with the historical SSC Phase XIV evidence. Use `--code SR10326` or `--post-id N` for a single case. Only seven of 386 codes have conditional qualification details. The 33 withdrawals and two later cancellations stay separate from 351 unverified codes. The snapshot does not establish coverage of later changes. Individual SSC decisions still need support for exact birth-date windows, concessions and separate qualification dates. No SSC records were published or scheduled.

Run `python manage.py audit_publication --details` for the review queue. New source PDFs are checked against their byte hashes and legacy text against UTF-8 text hashes. Legacy PDFs still require independent source verification. Approval requires the evidence fingerprint from the reviewer screen. The local audit found 73 blocked notices, nine without individual posts and 64 needing post review including six district placeholders. Eleven deadlines had elapsed. There were zero approved notices.

## APCRDA live ingestion and isolated candidate trial • 21 December 2026

GovMatch read the [APCRDA careers table](https://crda.ap.gov.in/APCRDAV2/Views/Careers_View.aspx), excluded one internship, matched both contract numbers and both date ranges against their PDFs and saved two pending notices in local development. The table supplies the exact closing times. The PDF issue date is not assumed to be the publication date. The repeat live dry run found two duplicates, zero new notices and no errors. The stored files matched the downloaded hashes.

| Notice | Local records | Evidence | Closing time in IST |
| --- | --- | --- | --- |
| 12/2026 | Notice 68, posts 143–149 | [Technology contracts](https://crda.ap.gov.in/apcrdacommuni/Media/APCRDADOCS/Careers/Notifications/91de08f8e465432e918084c5ede5e617.pdf), 7 roles and 10 positions | 28 December 2026 at 23:59 |
| 13/2026 | Notice 69, post 150 | [Legal contract](https://crda.ap.gov.in/apcrdacommuni/Media/APCRDADOCS/Careers/Notifications/4f787ab342674eae9b03df612bdfef11.pdf), 1 role and 2 positions | 23 December 2026 at 23:59 |

Technical extraction checks the advertised total and matches the row number, name and seats to each essential experience section. It retains the named specialization and nested requirements. The junior role requires one year and excludes internships. Two years is preferred. No minimum legal experience duration is inferred from the one-year contract term. The evaluator checks total reported duration only. Staff must still verify qualifying work, skills, degree equivalence, age cutoff, conditions and later amendments. Reviewer previews now compare sibling posts using the same fictional profile.

Matching APCRDA notice numbers within the source propose version links. A changed PDF or closing time creates a pending revision. Publication retires its ancestors. An older snapshot reappearing after a newer one reports a conflict. This does not infer withdrawals from disappearance or resolve changes across different official numbers. Previously approved terms remain visible until review. Unrecognized PDF layouts fail ingestion and require investigation.

Local development now has **67 pending notices and zero approved**. Only APCRDA is enabled for manual ingestion. There is no scheduled run or external delivery. UPSC post 142 now points reviewers to pages 1–6. The earlier checkpoint below describes the state before APCRDA ingestion.

The focused Django run passed 148 tests with one skip. A subsequent seven-test contract run included the official replay in an isolated PostgreSQL database. Simulated approval made all eight roles visible to a fictional candidate, all requiring verification. Two alert scans produced eight then zero new alerts. Replay requires the private research captures and skips when unavailable. These results measure workflow behavior, not eligibility precision.

## UPSC direct recruitment trial • 21 December 2026

Local development now has recruitment migrations through 0007, 65 pending notices and no approved notices. The original 64 notices remain pending. Notice 67 and post 142 are the new local records. On other databases follow the post link in the review queue. No crawler was enabled or external mail sent.

The [UPSC advertisement](https://www.upsc.gov.in/uploads/2026/12/AdvtNo-15-2026-Engl-111226.pdf) identifies vacancy 26121501212 on page 1, qualifications on pages 2–3, the cancellation of 26091202226 and need to apply again on page 4, and the application cutoff on page 6. [PIB release 2349229](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2349229&lang=2&reg=48) independently corroborates the application window. The board's PDF controls the time. The summary is a manual transcription, not a cached PDF or a verified verbatim excerpt. Both hosts returned HTTP 403 when the project client requested robots.txt. The client remained blocked. Check for later amendments before publication.

Run `python manage.py stage_upsc_15_2026` to validate the example and add `--stage` to create the pending record once on a database with a UPSC source. Existing records are never overwritten. Publication remains separate. Earlier applications are not copied to the new vacancy. The cancellation is recorded in the summary, not automatically linked to an older record.

In the reviewer queue choose **Test with a sample profile**. A fictional applicant born 1 January 1998 with five years of experience is 29 at the cutoff. The five-year law teaching or research duration may be sufficient. Both practitioner alternatives require age 30. Seven-year alternatives still need additional credited service. The preview never stores the sample. Rule version 3 compares listed category limits and route-specific durations but cannot establish recognized qualifications, eligible service, combinations of prior offices, citizenship, disability suitability or discretionary concessions. Pathway records stay at verification until expiry or cancellation. This is a screening aid, not a complete rules engine.

Time-specific deadlines use IST. At 18:00 on 1 January 2027 this record expires in discovery, public availability, application links, saved-result freshness and reminder checks. Date-only records keep their previous calendar-day behavior. A time change invalidates a queued reminder for the prior time. The earlier legacy comparison baseline covers unchanged flat rules only.

The full isolated suite ran 293 tests with one skip before the final review UI and alert changes. The final focused run covered 137 tests, with 136 passes and one skip. Tests use synthetic profiles, controlled clocks and isolated publication. The local development server health check succeeded. No live candidate account was used.

## Earlier state on 21 December 2026

Local PostgreSQL reports 64 current notices pending review, zero approved and no recorded ingestion runs. SSC, RRB, TNPSC and IBPS are disabled locally. A separate read-only SSC board check parsed 30 rows from a reported 753 with no adapter errors. This is a recent English-language window. The count includes non-recruitment documents and is not a vacancy count. There was no live PDF import, deployment, automatic scheduling or external delivery.

## What candidates can use after migration and publication

1. Open the dashboard and choose **Find jobs for this profile**. The preview evaluates approved, current notices against the selected owned profile. It excludes cancelled, error, future-publication and expired notices. Unknown deadlines cannot yield eligible. Eligible posts appear first, followed by cases needing verification and unmet requirements. Each group is ordered by deadline. Recording a fresh evaluation requires POST.
2. Review the individual checks and official link. A verbatim quote requires a match in the stored text. The structured summary is not an official quote. Rule version 2 invalidates prior fingerprints on recheck. Historical results stay in the decision log.
3. Save or mark an application. The alert worker checks the earliest recorded criteria when a saved or applied result has no prior alert baseline. This preserves deadline and cancellation changes across manual rechecks. The first comparison only covers fields in the historical criteria hash. Later comparisons include source, title, URLs and document content. A revision does not automatically move an application to another post.
4. Open **Manage tracking** on an applied job. Staff can register official HTTPS references in the preparation resource admin with a section or page and a resource type. Saving confirms review. A change to the notice or any post in the reviewed set invalidates its resources until staff review again. The application deadline may pass while exam preparation continues. No official resources were preloaded.

## Operational checks

Use the project requirements including Django 5.2.20 or a compatible later 5.2 patch. Apply recruitment migration 0006 in the target environment before serving applied-job pages. The migration adds a resource table and does not populate it. Run `python manage.py operations_status` for the source inventory, latest attempt, discovery count, SSC listing window and review counts. An empty unverified listing fails and an item cap produces partial coverage. A successful SSC window covers at most three pages of ten entries. Unknown links and missing pages do not imply withdrawal. The HTML fallback cannot turn a failed board request into a successful run.

See [ingestion](../django-ingestion-operations.md) and [alerts](../django-phase8-operations.md) for the existing operator commands. A live rollout needs a reviewed source configuration, recent successful runs and verified publication. Do not bulk approve imported notices. No scheduler or email provider has been activated.

## Validation record

- The full isolated PostgreSQL run executed 290 tests, with 289 passing and one skip. After the final adapter and alert edits, 56 targeted tests passed. The integrated test in recruitment/test_ingestion.py starts with mocked HTTP and a generated PDF. It verifies pending isolation, extracted maximum age, reviewer-supplied education fields and deadline, discovery, application, cancellation, removal from discovery and retention of the application. No test establishes real-world qualification accuracy.
- Windows verification used the existing .roadmap-clean-20261216-no-pip.tmp interpreter and the native Windows PowerShell module path for Get-Acl. The default interpreter is Django 5.0.14 and fails the project's version check. The verification script preserves isolated databases.
- The legacy comparison covers 744 golden-data pairs and 527 additional pairs. Of 1,271 comparisons, 195 eligible and 82 ineligible verdicts became check. There were no direct reversals. The report still exposes wording and verdict differences and compares the full difference set against the version 2 baseline. This measures drift, not ground truth.
- Nine archived pages supplied 90 attachment observations. The [offline SSC evidence index](../../research/r16/priority/ssc_evidence.py) reconciles 382 original codes, four additions, 33 withdrawals and two cancellations. Seven codes have detailed qualification samples, two of those cancelled. All 351 remaining codes are unverified. Run `python -B research/r16/priority/ssc_evidence.py` to emit the evidence index. The priority research suite passed 117 tests. These records stay outside Django publication.

## Remaining work in priority order

| Outcome | Evidence required before release |
| --- | --- |
| Candidates see confirmed matches | Resolve missing evidence for conditional roles and compare decisions against independently labelled positive and negative cases. Check later amendments before wider release. |
| Revisions affect the right posts | Promote the historical SSC code and document receipts into independently reviewed vacancy versions. Check new issuer changes and ambiguous links before publishing. |
| Alternative qualifications are evaluated correctly | Verify route-specific requirements for SR10226 and SR10326 against original documents. Add evidence for nationality, domicile, training, concessions and skills. Until then complex cases require review. |
| Monitoring catches gaps | Measure missed entries across days, validate district and Central adapters on held-out official pages and confirm the weekly SSC repeat. |
| Alerts and preparation reach candidates | The isolated delivery rehearsal passed 12 tests. Measure source publication to local alert including polling and review. Repeat discovery benchmarks as the catalogue grows. Keep delivery checks on isolated recipients. |

