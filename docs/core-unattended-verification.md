# Unattended verification follow-up

The [registered task report](core-scheduled-verification.md) records the subsequent scheduler checks and the updated reservation analysis.

25 December 2026 · local development · [official Railway and source audit](core-official-railway-audit.md)

The daily Django ingestion entry point now runs read-only verification after collecting source receipts. It keeps aggregate results in `eligibility_evidence.unattended`. The scheduled trigger was already configured. This change was exercised through the verification command and source probes. A subsequent scheduled run of this version has not yet been observed.

Run `python manage.py verify_core_eligibility --unattended` against the latest receipt or append `--refresh-railway` to recheck official editions. The command does not publish notices, read candidate profiles, store decisions or send mail. A clean verification result means the checked logic agreed with available evidence. Consult the daily source statuses separately for missing or blocked feeds.

## Verified scope

| Category | Allocation checks with an answer | Unresolved cells | Approved open posts |
|---|---:|---:|---:|
| UPSC | 7 | 0 | 1 |
| SSC | 18 | 0 | 0 |
| Railway | 2,075 | 5 | 0 |
| Banking | 4,609 | 0 | 0 |
| APPSC | 5,473 | 28 | 0 |
| Total | 12,182 | 33 | 1 |

Counts compare vertical seat availability against recorded figures across historical editions and current evidence. They are not vacancy counts or candidate verdicts. Missing or incomplete rosters are separate from the 33 cells. Eleven UPSC rows had partial figures, one Railway JE roster was unavailable, ten bank units had no report and six role rows used shared pools. The archived SBI PO reference stays outside daily totals.

- The verifier runs five synthetic controls per category, covering eligible, ineligible, review, closing time and cancellation. It also compares the dashboard preview with full evaluation for three synthetic profiles per approved open post. The sole open UPSC post returned review for all three. There were no other approved open posts to exercise in local data.
- All six detailed Railway schedules passed fresh verification. The [official JE link](https://www.rrbapply.gov.in/assets/forms/CEN_04_2026_JE.pdf) still returned the known eight-page FAQ. A content replacement now triggers review and prevents reuse of the earlier JE FAQ criteria. The original and revised JE allocations remain unverified.
- The five Ranchi checks concern one SER nursing row. The four reported seats have three classified positions. The APPSC Forest Beat Officer verifier now resolves sixteen zero SC aggregates without assigning any positive seat to an uncertain subgroup. Four positive aggregates plus 24 GST open/local cells remain uncertain.
- [UPSC advertisements](https://cms.upsc.gov.in/advertisements/) returned HTTP 200. [RSS](https://cms.upsc.gov.in/rss-feed/) still listed advertisements 15 and 16 with no changed links compared with the previous receipt. The PDF host returned HTTP 403 for crawler policy. The monitor compares new and replaced RSS links without inferring withdrawals.
- [SBI careers](https://sbi.bank.in/web/careers/current-openings) and the original PO PDF returned HTTP 404. The [indexed IBPS PO campaign](https://ibpsreg.ibps.in/sbipojun26/index.php?stat=0) shows the original closing date of 8 July, but the local HTTP probe returned 500. Five other registrations still worked. No broader URL exception was retained.

## Validation

The initial focused run passed 169 tests. The final follow-up passed 60 tests, including disputed district zeros, JE replacement handling and UPSC feed comparison. The suites overlap. Ruff and Git whitespace checks passed. The live read-only command left both existing results and decision versions at 107 each and found no running ingestion records. No original PDFs or published statuses changed.

Primary access and authority corrections remain outstanding. Do not enable automatic publication or interpret controls as real-world candidate clearance. Recheck the next daily archive for the unattended summary and investigate any changed source before approving revised terms.
