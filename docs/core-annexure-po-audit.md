# Core recruitment verification update

The [official Railway follow-up](core-official-railway-audit.md) supersedes the earlier board-only findings and records the remaining exceptions.

25 December 2026 · local development · [previous monitoring and roster audit](core-roster-audit.md)

## What the checks established

The 11:19 IST receipt contained 168 monitored evidence rows across UPSC, SSC, Railway, Banking and APPSC, including historical versions. Of these, 151 had category tables or shared pools, 14 had partial figures and three had no roster. The detailed verifier includes one additional archived SBI PO reference. It does not count that row as monitored.

All 155 focused tests passed on isolated PostgreSQL, including the candidate service's eligible, ineligible and review cases for each category and its rejection of five pending fixtures. Ruff and the Git whitespace check passed. In a separate read-only replay, the stored documents had zero verification failures. The APPSC SC-I example found a reported seat in CZ-I, the SSC RBSS example found no ST seat, the UPSC example met the base birth-date window, the Railway Section Controller example found no PwBD allocation and the banking example found a reported SC seat in Andhra Pradesh. The additional PO case reached its attempt cap. All six required review. There were zero saved decisions on pending core notices. A missing reserved seat alone does not exclude open competition.

## Access and monitoring

- UPSC CMS and [RSS](https://cms.upsc.gov.in/rss-feed/) returned HTTP 200 and listed advertisements 15 and 16. The direct advertisement PDF was blocked by the host's crawler policy. Official Gazette copies cover specific exams only.
- SBI's primary route and both tested PO document paths returned HTTP 404. Neither tested IBPS registration path for PO succeeded. The indexed advertisement supports manual reference checks only. Five other registration checks from the earlier run do not verify PO.
- The Bengaluru RRB site disallowed automated retrieval. The tested CEN 07 FAQ URL returned HTTP 404. Six other FAQs were verified. A guessed path failing does not prove that a notice is absent.
- SSC, IBPS and APPSC succeeded in the earlier scheduled-task replay. Overall daily coverage remains incomplete. These targeted probes did not overwrite the receipt or change allowed domains.

## SBI Probationary Officers

The [indexed SBI advertisement](https://sbi.bank.in/documents/77530/57941334/18062026_1_Detailed_Adv.2026.pdf/1f1a9532-8a2f-6e59-08a0-616d62a497b1?download=true&t=1781759726353&version=1.0) supplies 1,500 posts including 54 backlog posts. The 61 disability positions overlap the vertical categories. The checker compares citizenship, graduation or accepted equivalents, proof by 30 September 2026 and birth dates from 2 April 1996 through 1 April 2005 inclusive. It checks OBC-NCL issue dates, EWS certificate year, benchmark disability evidence by the original 8 July closing date and separate military service and release conditions. Military relief is not added to category relief.

Supply both prior mains and qualifying single-exam counts, including explicit zeros. Exclude preliminaries. The general and EWS cap is six, rising to nine for qualifying PwBD claims. OBC has nine and documented SC/ST claims have no cap. Missing proof remains unresolved. Later amendments, suitability, antecedents and joining checks still require review.

Run `python manage.py verify_core_eligibility --details` and then `python manage.py verify_core_eligibility --facts synthetic.json` with this boundary case.

```json
{"CRPD/PO/2026-27/09":{"category":"UR","dob":"1996-04-02","graduate":true,"qualification_date":"2026-09-30","po_main_appearances":5,"po_single_exam_appearances":1}}
```

## Railway Annexure B

The [141 board rows](review/railway-annexure-b-2026.csv) aggregate posts and railway units. The links below identify third-party copies used for transcription only. Neither CSV feeds ingestion or candidate decisions. Blank fields mean unavailable or unspecified. Horizontal counts overlap vertical counts.

| CEN and review copy | Boards | Original printed total |
|---|---:|---:|
| [03/2026](https://nokaribagha.com/wp-content/uploads/2026/07/CEN_03_2026.pdf) | 21 | 119 |
| [04/2026](https://download.oliveboard.in/pdf/RRB-JE-Notification-2026.pdf) | 21 | 3993 |
| [05/2026](https://download.oliveboard.in/pdf/RRB-Paramedical-Detailed-Notification.pdf) | 20 | 590 |
| [06/2026](https://calientjobs.com/wp-content/uploads/2026/10/RRB-NTPC-Graduate-2026-Notification.pdf) | 21 | 3548 |
| [07/2026](https://beinsarkari.com/uploads/notifications/2026/rrb-ntpc-undergraduate-cen-07-2026.pdf) | 21 | 1688 |
| [08/2026](https://download.oliveboard.in/pdf/Railway-Station-Master-Notification-Out.pdf) | 21 | 1265 |
| [09/2026](https://updatxams.in/uploads/telegram/docs/tg_10496_RRB_CEN_09_2026_Isolated_Category_Notification_c0aa1a.pdf) | 16 | 191 |

The Ministry releases corroborate the [graduate NTPC](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2321873&lang=2&r=&reg=48) and [Station Master](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2329071&lang=1&reg=48) totals only. The [reported JE revision](https://www.oliveboard.in/rrb-je-notification/) adds 494 to reach 4,487. The [21 revised rows](review/railway-je-revision-unverified.csv) remain separate pending an official corrigendum.

Run `python scripts/reconcile_railway_annexures.py` to check board counts, vertical columns, totals and JE board sets. Two exceptions remain.

- CEN 04 Ranchi has a short horizontal row. The final backlog field is unknown.
- CEN 05 Ranchi reports 21 but the five categories sum to 20. National vertical counts sum to 589 against 590 printed. A [second copy](https://www.sarkaridisha.com/wp-content/uploads/Railway_Paramedical_CEN_05_2026_Notification.pdf) helped check Siliguri but did not resolve Ranchi.

Official post-by-board allocations, applicable amendments and the missing FAQ still need confirmation. APPSC Group II code 06 has conflicting SC-II zone figures and Forest Beat Officer has a repeated subgroup heading. Keep those splits unresolved until corrected schedules are available. Actual service history, locality and individual certificates require independent review.
