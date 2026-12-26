# Official Railway schedules and five-category verification

See the [unattended verification follow-up](core-unattended-verification.md) for the later daily controls, source probes and allocation results.

25 December 2026 · local development · [earlier access and SBI PO findings](core-annexure-po-audit.md)

## Coverage and monitoring

The earlier review had six FAQ observations, no verified board allocations and no CEN 07 receipt. The registered local daily task was ready. Running its development ingestion entry point on demand finished at 12:20:18 IST. The archived receipt matched the live JSON byte for byte. The job returned a nonzero status for incomplete source coverage. It created no new notifications. Its document audit reported no failures.

| Category | Daily source results | Evidence limitations |
|---|---|---|
| UPSC | CMS listed 10 items. The [RSS feed](https://cms.upsc.gov.in/rss-feed/) worked. | Partial. Direct PDF retrieval hit crawler restrictions and an exam document link was missing. The applications portal landing page does not prove vacancy terms. |
| SSC | The [SSC board](https://ssc.gov.in/home/notice-board) succeeded with five discoveries. | Six reconstructed roles. Appointment and service exceptions still require proof. |
| Railway | Six official detailed editions plus the JE FAQ. | Discovery remains incomplete. Bengaluru and North Eastern Railway blocked automated collection. The CEN 07 FAQ was unavailable, but the full original was verified. |
| Banking | [IBPS](https://www.ibps.in/) succeeded with 46 discoveries. Five SBI registration pages confirmed dates. | SBI careers, archives and PO document paths returned 404. The PO registration failed. The [indexed PO notice](https://sbi.bank.in/documents/77530/57941334/18062026_1_Detailed_Adv.2026.pdf/1f1a9532-8a2f-6e59-08a0-616d62a497b1?download=true&t=1781759726353&version=1.0) remains a separate staff reference. Bank of Baroda surfaced five links but blocked retrieval. |
| APPSC | 30 discoveries and 88 reconstructed roles. | Individual certificate checks and two printed ambiguities remain. |

There were 169 monitored evidence rows and one additional archived PO reference. They include historical versions. Only CEN 04 lacked any roster. Among the monitored rows, 157 had vertical allocations or shared pools, 11 had partial totals and one had no allocation. None of these counts measures the number of approved live vacancies.

## Official Annexure B

The [post export](review/railway-official-posts-2026.csv) contains the original published values. Each row identifies a board, post category number and railway or production unit. Blank cells identify columns the notice did not report. Horizontal figures overlap the total. PDF page numbers below count the cover.

| Official original | PDF pages | Boards | Unit rows | Vacancies |
|---|---:|---:|---:|---:|
| [03 Section Controller](https://www.rrbapply.gov.in/assets/forms/CEN_03_2026.pdf) | 39 | 21 | 28 | 119 |
| [05 Paramedical](https://www.rrbapply.gov.in/assets/forms/CEN_05_2026_PM.pdf) | 31–35 | 20 | 101 | 590 |
| [06 Graduate NTPC](https://www.rrbapply.gov.in/assets/forms/CEN_06_2026_NTPC_G.pdf) | 31–37 | 21 | 101 | 3,548 |
| [07 Undergraduate NTPC](https://www.rrbapply.gov.in/assets/forms/CEN_07_2026_NTPC_UG.pdf) | 33–40 | 21 | 96 | 1,688 |
| [08 Station Master](https://www.rrbapply.gov.in/assets/forms/CEN_08_2026_StationMaster.pdf) | 33 | 21 | 30 | 1,265 |
| [09 Isolated Categories](https://www.rrbapply.gov.in/assets/forms/CEN_09_2026_IsolatedCategory.pdf) | 32–36 | 16 | 60 | 191 |

All 416 unit rows reconcile with the 120 printed board rows, including the printed Ranchi discrepancy. The checker accounts for the different orders of HI and LD, merged cells and the Bangalore/Bengaluru name variation. The original [board transcription](review/railway-annexure-b-2026.csv) remains research evidence. The application uses official PDF receipts and independently pinned table hashes. It does not import the review CSVs.

- **Ranchi JE.** The [review copy, pages 55–56](https://download.oliveboard.in/pdf/RRB-JE-Notification-2026.pdf#page=55) contains six rows totalling 122, with zero backlog MD. That fixes the transcription gap. The RRB Apply link labelled JE returned an eight-page FAQ. The 21 original JE boards and the [separate reported revision](review/railway-je-revision-unverified.csv) remain outside decisions until an official detailed edition and applicable corrigenda are obtained.
- **Ranchi paramedical.** PDF page 34 reports one UR, one SC and one ST position in SER Nursing Superintendent against four total. The missing category is unknown. The board has 20 classified against 21 printed, and the national total has 589 classified against 590 printed. The verifier withholds a category answer for the ambiguous row and board aggregate. ECR nursing and both pharmacy rows can be checked separately.
- **APPSC Group II, code 06.** Page 28 lists OC as 5 open and 16 local, while its cells give 4 and 17. SC-II lists 0 and 2, while its cells give 1 and 1. Both differences offset across 40 seats. The verifier exposes all six zones and withholds disputed splits. It does not assign a seat based on an inferred swap.
- **APPSC Forest Beat Officer.** Pages 15–16 show ten districts, 23 seats and two included women's reservations. The rendered table places Prakasam local under BC-D. Two SC columns repeat the same heading. The four SC positions stay aggregated until the issuer clarifies the subgroups.

## Automated checks and controls

The staff verifier uses the original closing date, detailed DOB windows and supplied proof. It supports category-specific qualification routes for nine paramedical and seven isolated posts, the undergraduate marks exemption, and degree checks on the other verified editions. A qualification date alone does not prove an award. Medical suitability, special concessions, amended terms and ambiguous evidence still require review. A board total alone cannot establish a post-level reservation.

Run `python manage.py verify_core_eligibility --details` for the stored receipt, or add `--refresh-railway` to check official originals without replacing it. Pass `--facts synthetic.json` to compare specific rows. Example inputs follow.

```json
{
  "CEN-05/2026": {"roster_unit":"RANCHI","railway_post":5,"railway_unit":"SER","category":"SC","railway_education":{"pharm_d":true,"pharmacy_act_registered":true}},
  "CEN-07/2026": {"roster_unit":"RANCHI","railway_post":4,"railway_unit":"ECR","class12":true,"class12_percent":49,"category":"SC","category_certificate":true},
  "131/1": {"roster_unit":"PRAKASAM","local_claim":true,"category":"BC","ap_subgroup":"BC-D"}
}
```

The daily monitor flags a changed original and stops using the old FAQ for that edition. It compares hashes and registration deadlines on matching sources. A missing page is not proof of cancellation. The comparable listing windows showed no new document links or changed exam deadlines. The new hash and registration comparison branches were exercised with synthetic changes. Separate corrigenda on inaccessible listings can still be missed.

## Verification

- A second live run of `verify_core_eligibility --refresh-railway --details` matched six originals and 120 boards with no audit failures. All 170 entries still required review. No ingestion attempt remained running.
- Across the full source registry there were zero results on pending core notices. A separate unfiltered query found 107 historical results against pending notices with no source code, all checked on 5 November 2026. Those records predate this work. They were preserved and excluded from core coverage.
- The full scale-enabled PostgreSQL suite ran 480 tests with 479 passes and one skip. After adding the comprehensive allocation matrix and change safeguards, all 165 focused tests passed. Ruff and Git whitespace checks passed.
- The matrix checked 416 rows across five categories of reservation. It returned 2,075 definite availability answers and five unresolved answers for the same disputed SER row. These are seat checks. The separate Django candidate service test covered eligible, ineligible and review outcomes in each of five recruitment categories using approved synthetic fixtures. Five pending fixtures were blocked. No real email or decision was generated.
- The local replay verified 86 pending PDF hashes and zero candidate decisions on pending core notices. The strict integrity check verified 100 protected items and four working versions with no missing private artifacts. No schema or historical evaluator change was required.
- Historical parity matched the full v2 difference baseline for 744 golden and 527 supplemental comparisons. The frozen baseline contains 1,145 cases with differences, including 277 verdict differences. This establishes unchanged behavior, not agreement between the two engines.

## Outstanding work

Obtain the official JE and amendment schedules, the Ranchi nursing correction and APPSC clarifications. Restore reliable issuer access for UPSC PDFs, SBI openings and RRB discovery before declaring unattended coverage. Keep live decisions behind approval and profile ownership checks.
