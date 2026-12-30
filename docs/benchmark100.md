# GovMatch development benchmark and allocation review

## Scope and provenance

[Development manifest](../research/notification_benchmark/development.csv) records 100 distinct SHA-256 digests and official URLs. It includes 57 recruitment notices or exam-specific rule books and 43 supporting documents. Different editions of the same recruitment are intentionally included. Some are controls for inappropriate standalone drafts. The source PDFs remain in ignored local storage. Neither the manifest nor the review template contains candidate data.

The author of the extraction changes also set the development labels. This is an exposed regression dataset. It cannot establish accuracy on new recruitment families. The working golden scorer rejects these hashes for holdout even if the PDFs are copied to different paths. Independently label unseen cycles, keep originals and revisions together and follow the [adjudication protocol](extraction-validation.md). Do not count templates or a populated field as independently approved evidence.

The development routing test asks whether the reader produces a standalone draft. It does not test whether every role in a draft is correct. No label is passed to the parser. The reader sees only the exact PDF bytes. The previous column is the recorded output before the routing and page-boundary fixes. The one parse error counts as a missed document.

| Category | Documents | PDF pages | Primary | Supporting | Previous routing matches |
|---|---:|---:|---:|---:|---:|
| UPSC | 20 | 1,641 | 20 | 0 | 19 |
| SSC | 20 | 221 | 3 | 17 | 9 |
| Railway | 20 | 434 | 6 | 14 | 6 |
| Banking | 20 | 608 | 9 | 11 | 20 |
| APPSC | 20 | 868 | 19 | 1 | 20 |

The updated replay matched 100 of 100 routing labels on this development set, up from 74. All 31 original application closing dates in the labelled subset matched. These checks do not measure full post or candidate-decision accuracy. No independent field approval is claimed.

The 14 Railway controls include six FAQs and eight Railway service-rule Gazettes. PSC exam-specific rules can describe an actual intake, while general service rules do not establish a recruitment event. The first pass misrouted 25 supporting documents and encountered embedded form-feed characters on the 99-page Gazette. The revised reader preserves physical page boundaries, recognizes vacancy-only tables, FAQs and correction headings, and distinguishes an issuing Railway Board heading from a mention within UPSC exam rules.

Original page-one application deadlines are checked separately from effective dates after amendments. Page-one checks cover nine banking, three SSC and nineteen APPSC notices. A distinct fee-payment deadline cannot replace the registration deadline. The SSC SI notice on page 4 has two different age ranges. Shadow output keeps the SI Fire exception distinct from the general rule, and does not assign either to every role.

## Field verification

The separate PDFium reader agreed with GovMatch on 94 selected fields across all 57 primary documents. The shadow extractor now recognizes Gazette issue dates and Railway registration deadlines separately from payment deadlines. Those changes extend the original 31 date checks by 26. They do not update published dates.

| Category | Date checks | Other checks | Agreements |
|---|---|---|---:|
| UPSC | 20 Gazette issue dates | One CBI service requirement | 21 |
| SSC | 3 original deadlines | 6 cadre vacancy counts | 9 |
| Railway | 6 original deadlines | 15 Ranchi SER nursing allocation cells | 21 |
| Banking | 9 original IBPS deadlines | 12 age limits | 21 |
| APPSC | 19 original deadlines | Forest Beat Officer vacancy count and both age limits | 22 |

Both readers used the same development PDFs. The comparison reader initially missed three fields because a designation wrapped across lines. Its matching rule was adjusted before replay. Independent human review and unseen recruitment cycles are still needed to estimate accuracy. The banking sample gives no estimate for SBI.

The separate pdfplumber grid check reproduced both APPSC source conflicts below. The detailed notices and relevant amendments retained their previous hashes on retrieval. All 13 decisions remain conditional pending corrected issuer tables.

## First pass on additional notifications

The [six additional PDFs](../research/notification_benchmark/probes.csv) have distinct hashes outside the 100-document set. Reference values came from PDFium text and page inspection before running the PyMuPDF evidence reader. These checks compare the ordered values on the specified physical page. Both SSC age ranges must agree to pass their single check. They do not measure document routing, other pages, effective deadlines after amendments or eligibility decisions.

| Source | Page and printed evidence | First pass | After fixes |
|---|---|---:|---:|
| [UPSC Engineering Services 2023](https://egazette.gov.in/WriteReadData/2022/238806.pdf#page=64) | 64, issued 14 September 2022 | 1/1 | 1/1 |
| [SSC Stenographer 2024](https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/Notice_of_steno_2024_07_26.pdf) | 1, closes 17 August 2024. 4, grade C ages 18–30 and D ages 18–27 | 1/2 | 2/2 |
| [IBPS PO XIII](https://www.ibps.in/wp-content/uploads/2024/01/Detailed_Notification_CRP_PO_XIII.pdf) | 4, closes 21 August 2023. 5, ages 20–30 | 1/2 | 2/2 |
| [APPSC AEE 19/2022](https://psc.ap.gov.in/Documents/NotificationDocuments/AEE%20approved%20Notifn.%202022.pdf) | 1, closes 15 November 2022, ages 18–42. Payment closes a day earlier | 0/2 | 2/2 |
| [Railway management service amendment](https://egazette.gov.in/WriteReadData/2024/257775.pdf#page=4) | 4, issued 9 October 2024 | 0/1 | 1/1 |
| [Railway Board secretariat regulations](https://egazette.gov.in/WriteReadData/2026/273123.pdf#page=4) | 4, issued 1 June 2026 | 1/1 | 1/1 |

The initial result was 4/9. All nine matched after adjusting the shadow reader. These documents are now exposed and the golden scorer rejects their hashes for holdout. No independent human approval is recorded. Both Railway checks cover supporting regulations only. An unseen Railway recruitment notice is still needed for testing intake fields.

## Additional recruitment intake checks

The [intake manifest](../research/notification_benchmark/intakes.csv) fixes the original editions by SHA-256. Seven additional PDFs were absent from the earlier manifests and local archive comparison. The reader was tested on the printed values after reference transcription from PDFium and visual review of the Railway summary. The IBPS Clerks XIII document was excluded because earlier project documentation recorded its review. These are new documents from some familiar recruitment families. Two IBPS cycles share a format. No second human reviewer has approved the labels.

| Intake and physical page | First pass | Replay | Evidence checked |
|---|---:|---:|---|
| [UPSC Combined Medical Services 2020](https://egazette.gov.in/WriteReadData/2020/220732.pdf#page=43), 43–44 | 1/3 | 3/3 | Issued 29 July 2020. Below 32 generally, at most 35 for Junior Time Scale posts in Central Health Services |
| [SSC CGL 2022](https://ssc.gov.in/api/attachment/uploads/Archives/notice_CGLE_17092022.pdf), 1 | 1/1 | 1/1 | Original close 8 October 2022 |
| [Railway Level 1](https://www.rrbapply.gov.in/assets/forms/CEN_09_2025_level_1.pdf#page=4), 4 | 0/3 | 3/3 | Original close 2 March 2026, age 18–33, total 22,195. Fee payment ends 4 March |
| IBPS Specialist Officers [XI](https://www.ibps.in/wp-content/uploads/2024/01/DetailedAdvtCRPSPLXI.pdf#page=2) and [XII](https://www.ibps.in/wp-content/uploads/2024/01/Detailed-Advt.-CRP-SPL-XII.pdf#page=2), 2 | 2/4 | 4/4 | Age 20–30, closes 23 November 2021 and 21 November 2022 respectively |
| APPSC [Forest Range Officers](https://psc.ap.gov.in/Documents/NotificationDocuments/21_2022.pdf) and [Computer Draughtsman](https://psc.ap.gov.in/Documents/NotificationDocuments/25_2022.pdf), 1 | 4/6 | 6/6 | Both advertise eight. Age 18–30 and 18–42, close 5 December and 30 November 2022 respectively |

On first exposure 8 of 17 checks matched. Nine were missing. After tuning, all 17 matched. The comparison checks each selected page and field, counting each age range once. Separate regression tests check role scope and reject inconsistent carry-forward arithmetic. These figures measure shadow evidence extraction. No summary is assigned to individual posts. No amended dates, eligibility outcomes or reservation rosters are inferred from these checks. The golden evaluator excludes these hashes from future holdouts.

The refreshed APPSC [recruitment list](https://portal-psc.ap.gov.in/HomePages/RecruitmentNotifications) and [homepage](https://portal-psc.ap.gov.in/) had no new links relative to the preceding check. The two Railway board listings could not be retrieved by the guarded client. Level 1 is a separate recruitment from JE. The restrictions below remain in effect.

## Six-document field round

The [reference rows](../research/notification_benchmark/field_round.csv) were recorded from PDFium before running GovMatch. All six digests were absent from the earlier sets and local archive comparison. The Railway cover and date table were checked visually. The filename CEN7_2025.pdf identifies a file whose printed number is 07/2024. Two similar UPSC clauses on page 47 each contribute a value to the ordered list for each age bound.

| Source and physical pages | First pass | Replay | Reference fields |
|---|---:|---:|---|
| [UPSC Geo-Scientist](https://egazette.gov.in/WriteReadData/2022/238994.pdf#page=46), 46–47 | 1/3 | 3/3 | 21 September 2022, age at least 21 and below 32 in both clauses |
| [UPSC Medical Services](https://egazette.gov.in/WriteReadData/2021/228150.pdf#page=39), 39–40 | 3/3 | 3/3 | 7 July 2021, below 32 generally, Junior Time Scale maximum 35 |
| [SSC CHSL](https://ssc.gov.in/api/attachment/uploads/Archives/Notice_chsl_01022022.pdf), 1 and 3 | 2/2 | 2/2 | 7 March 2022, ages 18–27 |
| [IBPS PO XII](https://www.ibps.in/wp-content/uploads/2024/01/CRP_PO_XII_REV_ADVT.pdf), 1–2 | 2/2 | 2/2 | 22 August 2022, ages 20–30 |
| [Railway Ministerial and Isolated Categories](https://www.rrbapply.gov.in/assets/forms/CEN7_2025.pdf#page=2), 2 | 0/3 | 3/3 | Published 6 January, opened 7 January, closed 6 February 2025 |
| [APPSC Motor Vehicle Inspector](https://psc.ap.gov.in/Documents/NotificationDocuments/12_2022.pdf), 1 | 2/3 | 3/3 | 22 November 2022, ages 21–36, 15 fresh plus two carried forward |

First pass 10/16, with six missing values. All 16 matched after adjustments. This is a selected page and field comparison on previously unseen files from familiar issuers. There is no independent human adjudication, scoring of extra fields elsewhere, or claim about final eligibility. All six hashes are excluded from future blind scoring.

## Allocation review

[RRB CEN 05/2026](https://www.rrbapply.gov.in/assets/forms/CEN_05_2026_PM.pdf#page=13) section 9.2 explains why a separately listed PwBD backlog seat can be outside regular community numbers. The pinned PDF is 262799db7a35ea0da409e3dbe7c9000b1e58f4cdd53a3a0ff5c9562c54e971dd. On [page 34](https://www.rrbapply.gov.in/assets/forms/CEN_05_2026_PM.pdf#page=34) Ranchi SER nursing has UR 1, SC 1, ST 1, OBC 0, EWS 0 and Back-LD 1. The net is four. The board reconciles at 20 regular plus one backlog and the national figures on page 35 reconcile at 589 plus one. The disability seat is not assigned a community. Regular horizontal categories are not added to the net. Removing the backlog value reopens the discrepancy in a regression test.

The 29 December 2026 archived receipt was replayed read-only. Six original Railway editions now have 2,080 checked category claims, covering 416 post/unit rows. Across the five categories, 12,206 checks were determinate. The following 13 remain conditional. The automated audit now reports the source, page, raw counts and conflict alongside each unresolved decision. The older receipt itself has not been replaced.

### APPSC 37/2026, post 06

On [page 28 of the detailed notification](https://psc.ap.gov.in/Documents/NotificationDocuments/Group_II_Detailed_Notification_37_2026.pdf#page=28), OC cells sum to 4 open and 17 local. Subtotals say 5 and 16. SC-II cells sum to 1 open and 1 local. Subtotals say 0 and 2. Both versions agree on 21 OC and 2 SC-II overall. The table has 40 seats. The nine affected decisions are alternatives dependent on the correction, not nine missing seats.

| Zone | Claim | Printed counts requiring review |
|---|---|---|
| I | Local | SC-II 0 |
| II | Local | OC 2, SC-II 0 |
| III | Open | OC 0, SC-II 1 |
| III | Local | SC-II 0 |
| V | Local | SC-II 1 |
| VI | Local | OC 2, SC-II 0 |

The separate grid checker holds the other communities and all zone capacities fixed. The printed OC and SC-II subtotals require both SC-II seats to be local. Five zones can each hold both seats. There are five allocations with both in one zone and ten with one each in two zones. Comparing all 15 with the original printed cells changes availability in exactly the nine claims above. No single allocation follows from the totals. The regression test compares the enumerated set with the eligibility engine's independently calculated bounds.

### APPSC 18/2026, Forest Beat Officer

[Page 15](https://psc.ap.gov.in/Documents/NotificationDocuments/FBODetailedNotification_182026.pdf#page=15) prints SC headings I, II, I and corresponding column totals 4, 0, 0. Four rows contain a single SC seat in the first column. These are Nandyal local, Tirupati local, Annamayya local and Chittoor open. Keep the aggregate and withhold the uncertain subgroup. The [joint corrigendum](https://psc.ap.gov.in/Documents/NotificationDocuments/Corrigendum_FRO_FSO_FBO_Group_II.pdf) and [forest errata](https://psc.ap.gov.in/Documents/NotificationDocuments/Errata_FSO_FBO.pdf) do not supply corrected reservation tables. The portal's application correction facility is not an issuer revision to these matrices.

### Railway JE 04/2026

The [RRB Apply attachment](https://www.rrbapply.gov.in/assets/forms/CEN_04_2026_JE.pdf) returned the same eight-page FAQ with digest b31e86b7d037450194a278a98d20f7ca65d75827a7451e3a6dd2ced65da788e4. It cannot verify the board matrix. The [detailed notice lead](https://www.rrbthiruvananthapuram.gov.in/assets/pdf/Detailed_CEN_04_20262.pdf) and the correction host denied automated retrieval. A web reader received request-rejection HTML for the revision. Retain 3,993 and 4,487 as research transcriptions only. The arithmetic difference of 494 does not verify the amended edition. Require official full text, the two corrections and revised board rows before enabling this roster.

The [BhartiDesk transcription](https://bhartidesk.in/exam/rrb-je/2026/) implies a first increase of 36 across seven boards to 4,029. A [public copy of Corrigendum 2](https://www.resultbharat.com/NOTICE/RRB-JE-CEN-04-2026-Corrigendum-2.pdf#page=1) reports a further 458 to 4,487. The comparison uses recorded differences, so rerunning it does not refresh either source. All 14 named boards show changes. Bengaluru also differs despite an unchanged total of 299. The intermediate transcription gives OBC 79 and EWS 33 while the saved revision gives 80 and 32. Confirm both columns against issuer schedules before accepting either split. The script reports these research differences separately from arithmetic errors.

### Additional issuer checks

The [Bengaluru board](https://www.rrbbnc.gov.in/) directs readers to the [unified portal](https://rrb.indianrailways.gov.in/bengaluru). The guarded client could not establish permission to retrieve the unified listing or the second amendment. Ahmedabad, Chennai and Kolkata failed at the robots policy check. Mumbai failed DNS resolution. None supplied an authenticated JE schedule. The APPSC recruitment, home and detailed breakup pages produced no new links relative to the preceding snapshots. A stable link set alone cannot exclude in-place PDF replacement.

Fresh downloads of the two detailed APPSC notices, the joint corrigendum, the forest errata and the Group II extension matched the previous SHA-256 digests. No corrected matrix was present in these five files.

## Reproduction

Run from the repository root with the project interpreter. The 100-document command isolates text routing and date facts. OCR and table engines are tested separately by the narrower replay.

~~~text
python -B scripts/benchmark_notifications.py
python -B scripts/replay_field_probes.py
python -B scripts/replay_field_probes.py --intakes
python -B scripts/replay_field_probes.py --field-round
python -B scripts/crosscheck_notification_fields.py
python -B scripts/check_appsc_grids.py
python -B scripts/replay_hybrid.py
python -B scripts/reconcile_railway_annexures.py
python -B manage.py verify_core_eligibility --unattended
python -B scripts/verify_legacy_integrity.py --require-private
~~~

The optional --fetch-missing flag uses the guarded client and checks each expected digest before saving. Publishers can replace or withdraw files. A missing or changed edition must never be scored as a match.
