# Verification of the registered daily task

See the [later source recovery and registration check](core-monitoring-continuity.md) for the newest run.

25 December 2026 · local Windows development task · [previous evidence audit](core-unattended-verification.md)

## Registered task result

The second on-demand run started at 20:33:56 IST and finished at 20:39:12 IST. Windows reported Ready afterward with the next trigger on 26 December at 08:00 IST. The [archived receipt](../logs/daily-history/2026-12-25T15-09-12.127519+00-00.json) matched the live file byte for byte. The eligibility evidence audit returned no failures. The task and receipt checker returned exit code 1 because discovery was incomplete.

| Category | Controls passed | Definite allocation answers | Withheld | Discovery |
|---|---:|---:|---:|---|
| UPSC | 5 | 7 | 0 | Partial. [RSS](https://cms.upsc.gov.in/rss-feed/) was accessible, direct PDF retrieval was blocked and one exam document was missing. |
| SSC | 5 | 18 | 0 | Successful |
| Railway | 5 | 2,075 | 5 | Six original PDFs verified. Regional discovery blocked. JE remained FAQ only. |
| Banking | 5 | 4,609 | 0 | IBPS succeeded. Five SBI registrations were observed. [SBI careers](https://sbi.bank.in/web/careers/current-openings) returned 404, PO remained unavailable and Bank of Baroda blocked retrieval. |
| APPSC | 5 | 5,488 | 13 | Successful |

There were 12,197 definite availability answers and 18 unresolved checks. Missing rosters, partial figures, shared pools and non-reporting units remain separate. Each unresolved cell is listed under its evidence key in the receipt. The synthetic controls covered eligible, ineligible, review, deadline and cancellation cases. Only UPSC had an open approved post. Its three synthetic previews required review. No candidate profile data was used. All 86 pending document hashes matched, no attempts were left running, no new notices were staged and no results existed for pending core notices. The historical counts stayed at 107 results and 107 decision versions.

## How to check a run

The Windows task `GovMatch-Local-Daily-Ingestion` runs `scripts/daily_ingestion.py` daily at 21:00 IST using the signed-in user's limited account. Wake-to-run and start-when-available are enabled. The 26 December follow-up was a one-time check. Wait for completion before verifying the receipt.

New receipts record the Python launch before Django setup and the start of database
preflight separately. The scheduler check still requires launch within two minutes
of the Windows start. A matching time alone cannot establish the trigger type.
After resume, the monitor allows up to five minutes for a configured core listing
host to resolve. A timeout still leads to normal source checks and explicit errors.
This probe neither fetches documents nor changes source access rules.

```powershell
$info = Get-ScheduledTaskInfo -TaskName GovMatch-Local-Daily-Ingestion
$actual = ([DateTimeOffset]$info.LastRunTime).ToString('o')
$day = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTimeOffset]::Now, 'India Standard Time').ToString('yyyy-MM-dd')
python scripts/verify_daily_receipt.py --since "${day}T21:00:00+05:30" --task-start $actual
```

The checker rejects a receipt older than 26 hours, one before the requested time, a dry run, failed evidence retrieval, a mismatch with the timestamped archive, missing categories or inconsistent verification counts. It checks the five synthetic controls per category, the three previews per open approved post and the unresolved cell lists. It exits nonzero on a failed overall run even when all the available eligibility checks passed.

The first on-demand trigger at 18:25:38 IST finished at 18:28:42. A network interruption caused DNS errors on several sources including all six Railway annexures. Its [archived receipt](../logs/daily-history/2026-12-25T12-58-42.555258+00-00.json) was retained and the checker rejected it. No missing documents were silently replaced by old data. After DNS recovered, all six tested authority hosts resolved before the retry. The HTTP client now retries temporary DNS errors within its existing retry budget, still rejecting permanent failures and non-public addresses. The new retry branch was tested with injected DNS errors.

## Reservation review

The earlier 33 unresolved checks represented three issues, not 33 missing vacancies. No printed number was changed.

### APPSC Group II, post 06

On [page 28 of the official Group II notice](https://psc.ap.gov.in/Documents/NotificationDocuments/Group_II_Detailed_Notification_37_2026.pdf#page=28), OC cells add to 4 open and 17 local against subtotals of 5 and 16. SC-II cells add to 1 open and 1 local against 0 and 2. Each zone column balances and both overall category totals agree. Page 29 reports horizontal reservations. It does not correct the split.

For screening, keep the printed zone totals and unaffected categories fixed. Compare the printed cells with every distribution of OC and SC-II seats consistent with the printed open and local subtotals. In a column containing a combined capacity of C seats, a category can occupy at most the smaller of C and its subtotal, and at least C less the other category's subtotal, bounded below by zero. A yes or no is reported only if the bounds and printed cell all give the same presence answer. The warning stays on the record.

A separate enumeration of one open and 15 local distributions matched all 24 bounds on the original hash-checked PDF. Fifteen presence answers are invariant under these constraints. The following nine remain indeterminate.

| Zone | Open | Local |
|---|---|---|
| I | — | SC-II |
| II | — | OC, SC-II |
| III | OC, SC-II | SC-II |
| IV | — | — |
| V | — | SC-II |
| VI | — | OC, SC-II |

### APPSC Forest Beat Officer

[Page 15](https://psc.ap.gov.in/Documents/NotificationDocuments/FBODetailedNotification_182026.pdf#page=15) repeats a subgroup heading. Nandyal local, Tirupati local, Annamayya local and Chittoor open each have an SC seat with an uncertain subgroup. The [combined corrigendum](https://psc.ap.gov.in/Documents/NotificationDocuments/Corrigendum_FRO_FSO_FBO_Group_II.pdf) addresses paragraph 11.4 for the forest notices and post 05 for Group II. It does not resolve these four cells or the nine above.

### Railway

[Paramedical CEN 05, PDF page 34](https://www.rrbapply.gov.in/assets/forms/CEN_05_2026_PM.pdf#page=34) shows three classified positions and four total in Ranchi, SER, post 1. The five UR, SC, ST, OBC and EWS checks remain withheld for that row. The board-level discrepancy is not projected onto other posts.

[JE CEN 04](https://www.rrbapply.gov.in/assets/forms/CEN_04_2026_JE.pdf) is a separate missing schedule, outside the 33 checks. The known document is an eight-page FAQ. Neither the 3,993 original transcription nor the reported 4,487 revision can establish authoritative current allocation. The monitor detects replacement of this FAQ and requires fresh review.

## Tests

The focused PostgreSQL suite passed 173 tests. The follow-up suite passed 65 tests including temporary and permanent DNS errors and public-address validation. These suites overlap. Legacy integrity verified 100 assets and four working versions. The 744 golden and 527 supplemental comparisons matched the historical v2 difference baseline.
