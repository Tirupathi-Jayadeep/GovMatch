# GovMatch core monitoring · 24 December 2026 IST

**[Later verification and corrections](core-recovery-2026-12-24.md)** supersede this morning's counts, source limitations and interrupted-run status. The earlier observations below are retained for traceability.

The [initial audit](core-recruitment-coverage.md) records the starting inventory and implementation history. This follow-up distinguishes listing access, document retrieval, extraction and publication. A successful bounded check does not establish coverage of every exam.

## Local verification

The Windows task GovMatch-Local-Daily-Ingestion launches scripts/daily_ingestion.py from the local checkout under the development configuration. It runs daily at 08:00 IST, requires an interactive login, catches up when available and ignores overlapping starts. A PostgreSQL advisory lock also guards ingestion. The task stages documents only. It does not approve notices, evaluate live candidates or deliver email.

On 23 December the 22:54:40 on-demand run was stopped for a policy review before reaching Bank of Baroda. It added three SSC and nineteen IBPS leads. Windows returned 267014. The following run acquired the lock and recognized all nineteen duplicates. IBPS run 56 was subsequently backed up and marked partial under the ingestion lock.

On 24 December the registered task started on demand at 07:28:20 and wrote its receipt at 07:31:27. Task Scheduler returned 1 because some sources failed. Source runs 57–64 finished. The following counts refer to this execution.

| Category | Observed evidence | Limit |
|---|---|---|
| UPSC | [Active examinations](https://cms.upsc.gov.in/active-examinations/) and the [calendar](https://cms.upsc.gov.in/exam-notification/) corroborated three deadlines by title, attachment and time. CDS I and NDA I 2027 showed 24 December 2026 at 18:00, CBI DSP LDCE 5 January 2027 at 18:00. The public [application portal](https://upsconline.nic.in/) also displayed the CDS/NDA extension. Eight document leads. | The document host's [robots policy](https://www.upsc.gov.in/robots.txt) was inaccessible. Some detail pages lacked a verifiable attachment. No new official PDF or candidate verdict. |
| SSC | [Board](https://ssc.gov.in/home/notice-board) check succeeded. Three duplicates. The separate monitor read 80 of 757 board rows and verified three PDFs. No additions, edits, missing rows or PDF changes in that window. | A bounded window. Full reconciliation was not due. The staged tables and corrigendum do not establish individual credentials. |
| Railway | Bengaluru and North Eastern Railway attempted. Separate [RRB Apply](https://www.rrbapply.gov.in/) verification retrieved the [Station Master FAQ](https://www.rrbapply.gov.in/assets/forms/FAQs_Station_Master_CEN_08_2026_English.pdf) and [Isolated Categories FAQ](https://www.rrbapply.gov.in/assets/forms/FAQs_Isolated_CategoriesCEN_09_2026_English.pdf). | Both primary policies returned HTML rejection or error pages. Chandigarh and Secunderabad also failed transport checks. The FAQ monitor checks two identified editions only. No full CEN discovery or inference of medical and educational standards. |
| Banking | [IBPS](https://www.ibps.in/) checked 42 documents, 23 new and 19 duplicates. [Bank of Baroda](https://bankofbaroda.bank.in/career/current-opportunities) surfaced five leads. | [SBI](https://sbi.bank.in/web/careers/current-openings) returned 404, including alternative official openings paths and a linked specialist PDF. The parser accepts versioned document-library links when service returns. [Baroda's policy](https://bankofbaroda.bank.in/robots.txt) excludes PDFs. No Baroda PDF was fetched during this execution. |
| APPSC | [Recruitment notifications](https://portal-psc.ap.gov.in/HomePages/RecruitmentNotifications) and [updates](https://portal-psc.ap.gov.in/) yielded 30 new documents. | Bounded listing. Earlier short notices, detailed editions and amendments require reconciliation. |

### Access controls and recovery

The earlier isolated rehearsal retrieved five Baroda PDFs because the Python standard parser missed the wildcard exclusion. Disregard that earlier coverage claim. The supplemental policy check now blocks matching paths, including query-string variants, before retrieval. The client rejects HTML challenge pages. The UPSC CMS exception is limited to its specific page-not-found title on its own robots URL without policy or denial markers. Ordinary HTTP 404 on a listing remains a failure. No login, certificate override, CAPTCHA solution or third-party mirror is used.

RRB Apply FAQ checking is supplemental when the main CEN attempt fails. The original editions state closing dates of 25 November and 4 December 2026 at 23:59 respectively. Pages 6 and 8 distinguish the qualification date from later payment or correction windows. A changed hash suppresses those values until reviewed. These old FAQs cannot establish current vacancies.

For an authorized local copy from an inaccessible site, use the read-only inspector with the actual official document URL and title. For example, from an environment with the application dependencies installed:

```powershell
python manage.py inspect_core_notice SBI .\notice.pdf --url $officialDocumentUrl --title $officialTitle
```

The command validates the source host, document path and PDF, records a digest and returns page references and excerpts. Operator-supplied origin remains unverified. It performs no network fetch, staging or publication and contributes no monitoring credit.

## Extraction and corrections

Reprocessing the 75 staged files reproduced their database text and hash. Seven reviewed editions yielded 80 draft roles. The other 68 documents remain leads, including amendments, tables and historical cycles. Reviewers can inspect drafts on previously staged placeholders without overwriting them. A repeated URL and hash does not force a new notice. New editions must be checked independently.

| Original | Drafts | Evidence and remaining checks |
|---|---:|---|
| APPSC 29/2026 | 1 | Six Endowments vacancies. Check the five-year advocacy condition at the notification date, service rules and concessions. Original close 28 December at 23:59. |
| APPSC 30/2026 | 31 | 160 lecturer seats. Multi-zone and zone rows reconcile with totals. Check pp. 3–11 for subject, methodology, language, professional qualifications, marks relief and alternatives. Original close 31 December at 23:55. |
| APPSC 37/2026 | 30 | 471 plus 249 equals 720. Separate age and physical standards for code 07 and certificate alternatives for 11–13. The original 11 December close and 21 December extension are distinct evidence. |
| IBPS CSA XVI and PO/MT XVI | 2 | Different base DOB windows, fee classes and result dates. CSA includes language, computer and military qualification checks. Reconcile the later CSA vacancy revision by area and bank. |
| IBPS Specialist Officers XVI | 6 | Role-specific education and course restrictions, computer study evidence and professional registration where applicable. |
| IBPS Regional Rural Banks XV | 10 | Separate scale-specific age windows, language provisions, professional qualifications and post-qualification service. This is a banking cycle. |

The quoted primary clauses matched their PDF pages and the pathways passed schema checks. Drafts remain review-only. Exceptions, alternative pathways, reservation rosters, supersession and application instructions still require human confirmation. No missing field is a positive eligibility finding. The frozen evaluator and historical assets are unchanged.

## Integrity and operations

The local PostgreSQL backup at `.core-backup-cfec8504f1ce.tmp/local.dump` passed the archive listing check. Its SHA-256 is `bc9da1a1ee9899db0bdf2fba68225090db6c1eb8145c83c8c7da97aae09bd6d5`. The post-rehearsal comparison retained all 1,175 original rows. Additions comprised eight sources, thirteen source attempts, 75 pending notifications and 104 post records including placeholders. No alert, account or candidate changes. No schema change or deployment.

The last receipt is in `logs/daily-status.json`. The updated script keeps timestamped receipts in `logs/daily-history/` and compares new document links and changes to already corroborated UPSC deadlines. Disappearing links never automatically cancel a notice. A missing source, partial attempt or failed SSC reconciliation prevents a green category.

## Automatic run and regression results

The Windows daily trigger started without intervention on 24 December at 08:00:01 IST. The receipt finished at 08:03:19 IST and matched the archived copy byte for byte. The next trigger was 25 December at 08:00 IST. All eight attempts (65–72) terminated. Exit code 1 accurately reflects incomplete access. This verifies one automatic execution, with no guarantee of future desktop availability.

| Category | Scheduled result |
|---|---|
| UPSC | Incomplete. Eight leads, three corroborated deadlines, no new documents. |
| SSC | Successful bounded run. Three duplicates, 80 of 757 rows and three PDFs rechecked. No changes observed. |
| Railway | Incomplete. Both primary sources blocked. Both supplementary RRB Apply FAQ hashes and cutoff passages verified. |
| Banking | Partial. IBPS 42 duplicates, SBI 404, Baroda five links with PDF exclusion enforced. |
| APPSC | Successful bounded run. Thirty duplicates. |

No new links or changed confirmed deadlines were observed across the four comparable listing windows. The scheduled run added eight attempts and zero notices or posts. All 75 notices remained pending with matching original hashes. The final comparison showed 21 additional run rows in total, with all pre-existing rows intact. Thirty Group II roles were persisted during staging. Fifty further role drafts are displayed on demand for six previously staged leads. The database still contains their placeholders.

The isolated scale-enabled Django suite ran 410 tests, 409 passed and one skipped. A time-sensitive test originally crossed the eight-hour session boundary. It now logs in under the simulated clock. The separate retained suite passed all 56 tests with database access. The eight receipt and evidence tests passed, as did Django system checks, Ruff and the Git whitespace check. The strict integrity check verified 100 artifacts and four working versions. The independent 1,852-file manifest had zero mismatches.

The eligibility differential matched the v2 baseline. Its output SHA-256 was `7d8d75adf3e6cda24e332ce1523d0cd3556d72c5407a10d99e133848bf5dfc45`. The existing field differences are unchanged. This establishes regression parity, not correctness of unreviewed role decisions.

## Remaining work

Obtain authorized document delivery for UPSC, SBI and the railway boards. Prioritize time-sensitive APPSC clauses and revisions, reconcile the IBPS and SSC updates, and independently verify any candidate-facing recommendations before release. Keep the five-category boundary until recurring access and recall have been demonstrated.
