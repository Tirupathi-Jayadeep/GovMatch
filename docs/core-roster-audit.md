# GovMatch roster and candidate service audit

25 December 2026 · local development · [earlier qualification report](core-eligibility-claims.md)

See the [Railway Annexure B and SBI PO follow-up](core-annexure-po-audit.md) for the subsequent access probes, offline allocations and synthetic replay.

## Scope of verification

Windows started the catch-up task at 10:50 IST. SSC returned ten rows on page one despite a request for fifteen. After the pagination correction the on-demand run from 11:13:43 to 11:19:18 IST recovered SSC and confirmed UPSC RSS advertisements 15 and 16. The archived receipt matched the current file. The aggregate remained incomplete because UPSC and Banking were partial and Railway was incomplete. SSC checked 80 of 760 records and four PDFs. Two new entries concerned shortlisted candidates. APPSC and IBPS also succeeded. No new vacancies were staged.

Of 168 evidence rows, 151 have category tables or shared pools, 14 have partial figures such as entry totals, and three have no allocation data. Counts include historical versions. The stored-document audit had zero failures. All 86 hashes matched, zero attempts were left running, and the original PostgreSQL snapshot lost no rows. No candidate results were present for pending core records. All 1,852 protected files matched, strict verification passed for 100 artifacts and four working versions, and eligibility parity matched the previous v2 baseline.

GovMatch checks published conditions against supplied facts. Every pending, indexed or FAQ-only role still requires review. The candidate service requires a current, approved notice and an owned profile. The staff verifier does not approve a notice or create a decision. All automated candidate tests used isolated PostgreSQL fixtures and local email.

## Evidence

- **UPSC.** The [official RSS feed](https://cms.upsc.gov.in/rss-feed/) supplies another public advertisement listing. A matching issuer, advertisement number, filename, year and link are required. It can identify [advertisement 16](https://www.upsc.gov.in/uploads/2026/12/AdvtNo-16-2026-Engl-241226.pdf) independently when the board is unavailable. Direct downloads remain restricted. The [indexed CBI notice](https://upsc.gov.in/uploads/2026/11/Notif-CBI-DSP-LDCE-2027-Engl-161226.pdf) supplies tentative category counts. The [NDA](https://egazette.gov.in/WriteReadData/2026/278759.pdf) and [CDS](https://egazette.gov.in/WriteReadData/2026/278757.pdf) Gazette tables distinguish entry streams and included NCC seats. New checks cover OTA marriage exceptions and the Air Force age condition.
- **SSC.** The [Grade C departmental table](https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/Notice_of_STENO-LDC_2026.pdf) on page 2 gives six tentative cadre allocations. The 11 CSSS disability seats are included within 287. Pages 8–9 distinguish prior regular Grade D service for IFS and RBSS and the training or transcription conditions. Individual appointment timing, selection standard and contingent cadres still need the controlling authority. Both SSC readers now follow a ten-row first page without skipping five notices when later pages would otherwise return fifteen.
- **Railway.** Six FAQ-based records remain separate from detailed vacancy tables. [Section Controller](https://www.rrbapply.gov.in/assets/forms/FAQ_ENGLISH_SECTION_CONTROLLER.pdf) distinguishes suitability from a reserved seat. Ministry releases provide [graduate NTPC role totals](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2321873&lang=2&r=&reg=48) and the [Station Master total](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2329071&lang=1&reg=48). JE, paramedical and isolated-category FAQs point to Annexure B in their respective CENs. No category breakdown was inferred from totals. CEN 07 and the board allocations remain missing. Regional Bhubaneswar and Chandigarh access checks were denied.
- **Banking.** IBPS original and historical annexures cover 46 role rows. The checker reconciles vertical counts by reported bank, state or UT, or the reported national total. A non-reporting bank remains unknown. Two split ST numbers on page 41 of an older RRBs XIV edition were checked against the other edition. The original PDFs are unchanged. Service and specified unremarried-woman concessions run separately, including the military age cap for assistants. SBI registration receipts gate the indexed checks. The [security advertisement](https://sbi.bank.in/documents/77530/57941334/03112026_1_ADV_Security%2BOfficer.pdf/69e017fe-5e1c-6312-c285-8855f9882102?download=true&t=1793713497818&version=1.0) gives a single shared pool across grades. [Fire](https://sbi.bank.in/documents/77530/57941334/04112026_FINAL%2BDRAFT%2BADVERTISEMENT%2BCRPD-SCO_29_ENGINEER.pdf/4d1be5a0-727d-61b5-1ea4-85570f437345?t=1793788834905), [data science](https://sbi.bank.in/documents/77530/57941334/20112026_Final_ADV_CRPD_SCO_2026-27_31.pdf/30ed8874-9669-c1eb-17bd-e8e4dfe534bb), Rajbhasha and Junior Associates figures are advisory. Junior Associates uses national regular figures only. State, backlog and horizontal schedules still require confirmation. SBI primary files returned 404.
- **APPSC.** All 88 reconstructed roles have an original vertical allocation or a shared pool, including lecturer, Group II, engineering and technical schedules. Separate open and local rows are retained where parsed. The forensic allocation is shared across four subjects. Group II code 06 has a conflicting SC-II zone split on page 28. Forest Beat Officer page 15 repeats a subgroup heading. Keep the aggregates and escalate the ambiguous splits. A carried-forward ten-year concession cannot establish eligibility for fresh SC/ST seats. District details, horizontal claims and actual community, service and locality certificates require independent review.

## Reproducing a staff check

Run `python manage.py verify_core_eligibility --details` to see each original roster, evidence type and available unit names. Then run `python manage.py verify_core_eligibility --facts synthetic.json` with keys present in the current output. Example local inputs follow.

```json
{
  "154/1": {"category":"SC","ap_subgroup":"SC-I","roster_unit":"CZ-I","local_claim":true,"local_certificate":true,"category_certificate":true,"ap_community":true},
  "161/4": {"cadre":"RBSS","category":"ST","pre_rule_regular_grade_d":true,"approved_months":36},
  "92/1": {"category":"SC","roster_unit":"ANDHRA PRADESH"}
}
```

An open competition seat can exist even when the selected category has zero reserved seats. A passing certificate check, a roster count and final appointment eligibility are different findings. Shared pools and overlapping horizontal seats must never be added across role rows. Multiple historical versions may cover the same competition.

## Tests

The scale-enabled Django run passed 460 of 461 tests with one skip during development. After the source and exception updates all 118 focused tests passed. The candidate service ran three synthetic cases in each category with eligible, not eligible and check outcomes. Five pending cases were blocked before any result was written. The approved synthetic fixtures retained three decision versions per category and generated no email. These tests establish service behavior on controlled criteria. They do not certify pending official notices for automatic decisions.
