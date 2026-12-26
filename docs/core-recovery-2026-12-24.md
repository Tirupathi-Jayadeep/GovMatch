# GovMatch · Source recovery and eligibility evidence

See the [later eligibility verification report](core-eligibility-verification.md) for updated counts, SSC parent recovery and the latest task outcome.

24 December 2026, local development environment. This follows the [initial audit](core-recruitment-coverage.md) and [automatic trigger verification](core-monitoring-2026-12-24.md).

## Operations

The final registered on-demand run at 18:55:43 finished at 19:03:20 IST. The archived receipt matched the current file. SSC succeeded with 90 of 758 rows and four checked PDFs. APPSC succeeded with 30 duplicates. IBPS succeeded with 46 documents, five new records and 41 duplicates. SBI registration and RRB FAQ checks retained five and six successful supplementary observations respectively. North Eastern Railway returned 404 in the evening. UPSC recognized three Gazette duplicates and detected advertisement 16/2026 on the listing, but the primary PDF was unavailable. The aggregate exit was 1. Zero attempts remained running. The next automatic trigger was 25 December at 08:00 IST.

IBPS attempt 56 was the only stale run. The original row was preserved in `.core-backup-cfec8504f1ce.tmp/run56-before.json`. Under the PostgreSQL ingestion lock, the repair checked the source, exact start timestamp, empty statistics and two later successful attempts before updating that row only. Its status is partial with an interruption marker and 19 created notices. Its finish timestamp records reconciliation time because the exact stop time was unavailable. The immediate post-repair query returned zero running attempts.

Windows automatically launched the 08:00 check at 08:00:01 IST. The later runs used the registered task on demand to exercise new code. The desktop task requires an interactive session. An incomplete source keeps the aggregate exit nonzero. Nothing was deployed, published or sent to candidates.

## Source coverage

| Category | Verified recovery | Remaining limits |
|---|---|---|
| UPSC | Three [CMS calendar](https://cms.upsc.gov.in/exam-notification/) rows matched the active exam title, filename, issue date and deadline. Exact Gazette editions were retrieved, validated and staged as pending. | Direct commission PDFs still unavailable. The fallback recognizes three editions only. A changed file cannot inherit rules. |
| SSC | The two MTS/Havaldar snapshots reconcile separately to 8,583 and 8,859. The Grade C LDCE correction changes the qualifying service date for Armed Forces Headquarters Stenographers to 1 July 2026. A later addendum covers separate CSSS cohorts. | These four files are corrections and counts. The parent examination rules remain necessary. |
| Railway | [RRB Apply](https://www.rrbapply.gov.in/) supplied six verified FAQ editions for CEN 03–06, 08 and 09 of 2026. The graduate NTPC file says 07 in its filename but 06 inside. The monitor uses the document identity. | The linked undergraduate 07 file returned 404. Bengaluru and North Eastern Railway returned non-policy HTML. The other board routes failed transport checks. FAQs establish limited original dates and qualification timing only. |
| Banking | IBPS recruitment monitoring plus five [SBI registration campaigns](https://ibpsreg.ibps.in/sbirajmoct26/index.php) on the IBPS host. Each parser checks the advertisement number, registration start and registration close independently of editing dates. | [SBI careers](https://sbi.bank.in/web/careers/current-openings) and a direct specialist PDF returned 404. PO registration failed. These known campaigns cannot discover new advertisements. Bank of Baroda PDF exclusions remain enforced. |
| APPSC | 31 documents processed. Detailed editions yielded 88 role drafts with 1,805 original seats. These include the eight engineering codes totaling 503 and the four forensic science codes totaling eight. | Preliminary versions, category adjustments, corrections and closed notices cannot be counted as currently available jobs. |

### UPSC original examination rules

The Gazette initially failed local issuer-chain validation. Windows verified the certificate through its standard trust system. The application subsequently validated the host and downloaded the rules over HTTPS. No certificate exception was added. Other machines need a working trust chain. The Gazette supplies examination rules independently of the restricted host. Each fallback is bound to a specific official URL and SHA-256. Application times come from the two matching UPSC listings.

| Official record | Review evidence |
|---|---|
| [CDS I 2027](https://egazette.gov.in/WriteReadData/2026/278757.pdf) | Five course rows, 451 provisional seats. Pages 41 and 43–45 give course allocations, birth windows, pilot-licence relief, marital conditions, qualifications and final-year proof dates. |
| [NDA and Naval Academy I 2027](https://egazette.gov.in/WriteReadData/2026/278759.pdf) | Six rows, 394 provisional seats. Pages 41–43 distinguish Army from the Physics, Chemistry and Mathematics routes and specify the birth window and certificate requirements. |
| [CBI DSP LDCE 2027](https://egazette.gov.in/WriteReadData/2026/278880.pdf) | Page 15 requires graduation and four years of qualifying regular service by 1 January 2026. Check the rank, clean record, age relief, medical standards and hard-copy route. No vacancy number inferred. |

The corroborated CDS and NDA deadlines were 24 December 2026 at 18:00 IST. The CBI listing showed 5 January 2027 at 18:00 IST. Check for subsequent amendments before use.

## Evidence reconciliation

All 85 staged records passed a read-only replay with stored publication and application metadata. The 31 detailed editions produced 146 role drafts across versions, comprising 88 APPSC, 46 IBPS and 12 UPSC drafts. The 54 supporting records comprise 38 IBPS, 12 APPSC and four SSC records. The drafts include historical cycles and two distinct files with identical RRB XIV qualification tables. They do not represent 146 unique open vacancies.

At the 80-record checkpoint the staff queue displayed 104 computed drafts for earlier placeholders and 50 evidence notices including the Group II correction reminder. The other 42 roles were stored during initial APPSC Group II and UPSC staging. Five queue requests rendered successfully with a synthetic verified staff request. An unverified request was refused. The subsequent five IBPS records are vacancy evidence. There were no candidate-facing eligibility decisions.

The evening check added two 24 December IBPS corrigenda and their [PO/MT vacancy annexure](https://www.ibps.in/wp-content/uploads/Annexure-I_PO_Updated-on-24.12.2026.pdf) and [specialist annexure](https://www.ibps.in/wp-content/uploads/SPL_Annexure-I_Updated_As-on-24.12.2026.pdf). The indicative totals are 8,302 and 1,109 respectively. A CSA listing moved to a dated cycle archive. Notices 80 and 158 share the same URL and bytes. Both were retained. The new duplicate check recognizes that exact title-prefix change while preserving altered files, closing dates and substantive title changes.

- The [24 December Royalty Inspector notice](https://psc.ap.gov.in/Documents/NotificationDocuments/Royalty_Inspector_DetailedNotification_24122026.pdf) supersedes the provisional listing for review. Nine posts, base age 18–44 on 1 July 2026. Applications close 18 January 2027 at 23:55 IST. The two-year practical experience condition is waived only with the specified postgraduate qualification alongside B.Sc. Geology. See pp. 1–2.
- The [SSC addendum](https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/Addendum_StenoLDCE_26_24122026.pdf) concerns direct-recruit CSSS Grade D select lists 2018 and 2019. The relief for approved service, result timing and continuous service differs by cohort. Check individual joining dates. The addendum leaves other terms unchanged.

- APPSC Group II code 05 changed from 20–44 to 18–44 as of 1 July 2026. The original is retained and the correction is surfaced for staff. Group II submission was separately extended to 21 December.
- The [IBPS XIV extension](https://www.ibps.in/wp-content/uploads/Corrigendum-for-Extension_CRP-RRBs-XIV.pdf) moved registration and payment to 28 September 2025. The [XV extension](https://www.ibps.in/wp-content/uploads/Approved_Corrigendum-for-Extension_CRP-RRBs-XV-002.pdf) moved them to 27 September 2026. The respective qualification dates remain 21 September. Replaying the September 2025 revised publication exposed the original closing-date conflict.
- The SBI registration checks cover CRPD/CR/2026-27/17 and specialist advertisements 28, 29, 31 and 32. Only registration information was captured. The Rajbhasha campaign showed 30 December 2026. The primary advertisement is needed before eligibility review.
- The rules do not automate every exception or reservation roster. Staff must reconcile edition changes, concessions, medical standards and primary application instructions before any release. No missing term is interpreted as candidate eligibility.

## Verification

After the last IBPS archive check, all 71 targeted ingestion and monitoring tests passed. All 85 pending PDF hashes matched. Comparing against the original PostgreSQL snapshot found zero missing or altered original rows. The added records comprise 54 attempts, eight sources, 85 notices and 123 post rows including placeholders. The interrupted attempt was created after that snapshot.

The evening SSC endpoint returned 15 records for page one but 10 for page two using the former 10-row parameter. The incomplete-window guard caught the inconsistency. Both readers now explicitly request 15 and validate the response size. Ingestion retains its 30-row bound. The independent monitor still requires at least 80 records and the prior head, with an opening-page replay. The final targeted run after the date, pagination and new-edition fixes passed 70 of 70 tests.

The scale-enabled isolated suite ran 415 tests with 414 passes and one skip before the final IBPS date correction. The retained suite passed all 56 tests. The independent 1,852-file protected inventory matched. Strict checks verified 100 artifacts and four working versions. Eligibility output matched the previous v2 baseline with SHA-256 `7d8d75adf3e6cda24e332ce1523d0cd3556d72c5407a10d99e133848bf5dfc45`. The pre-existing differences remain. Maintained-code lint and Git whitespace checks passed.
