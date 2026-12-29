# Daily source recovery and monitoring

## Current schedule from 26 December 2026

The Windows task runs daily at **21:00 IST**. Wait for completion if the task is still running. Use the actual task start and the expected 21:00 IST lower bound as described in the [verification guide](core-scheduled-verification.md#how-to-check-a-run). The earlier 08:00 timestamps below describe past runs.

## SSC notice board and shortlisting

The [28 December SSC correction](https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/Corrigendum_selectionposts2026_28122026.pdf)
amends Phase XIV shortlisting under paragraph 19.8. Its exact document digest and
clause identify it as supplementary evidence. It creates no role or candidate verdict.
The SSC board returned 100 rows on the first page even for a limit of 15. Discovery
retains the most recent 30 rows. Reconciliation follows the actual page size and
rechecks the first page at the negotiated size to detect changes.

## 26 December 2026 evening recovery

Windows reported one missed run and still showed the morning start after 21:00.
The [21:14:05 start](../logs/task-2026-12-26-2100.json) was requested manually via Task Scheduler.
The normal task action does not set the manual recovery field. Matching timestamps
therefore establish which receipt belongs to this run, but cannot establish an automatic wake.
The task had blocked battery starts and the active power plan disabled battery wake timers.
Both restrictions were removed. The exact reason for the missed start was unconfirmed.

The [21:20:07 receipt](../logs/daily-history/2026-12-26T15-50-07.627499+00-00.json)
matched its archive. PostgreSQL was already running and the idle sleep request was active.
All 25 controls passed with 12,201 definite allocation checks and the same 18 unresolved
cells. SSC and APPSC succeeded. Partial UPSC and banking access and incomplete Railway
discovery kept the overall exit code at 1. No ingestion attempts remained open.

## 26 December 2026 morning run and recovery

The [Windows observations](../logs/task-2026-12-26-0800.json) show Ready at 07:59:44 IST, Running at 08:00:15 with a recorded start at 08:00:01, then Ready with exit code 1. The next trigger advanced to 27 December at 08:00. No manual launch occurred in this interval. Operational history was disabled, so the trigger type cannot be independently confirmed from event logs.

The scheduled execution produced no new archive or ingestion attempts. PostgreSQL was unavailable. Its local log recorded an unexpected postmaster exit at 04:37 and Windows reported a 06:24 reboot. The existing database completed crash recovery at 08:05:27. All 87 pending PDF hashes matched, no ingestion attempts remained unfinished and there were no eligibility results for pending core notices. Existing eligibility result and decision version counts remained 107 each.

The [manual recovery archive](../logs/daily-history/2026-12-26T09-48-55.627654+00-00.json) covers 08:05:46 to 15:18:55 IST. Power events showed standby and resume during the run. Its 25 controls passed. It recorded 12,177 definite seat checks and 18 unresolved cells, with DNS failures for supplemental documents and registrations. Its bytes matched the live receipt. The verifier rejected this manual execution when supplied the Windows task start.

The [separate read-only retry](../logs/recovery-supplement-2026-12-26T09-52-10.655170+00-00.json) restored five SBI registration observations and 24 definite Banking checks. No earlier receipt was edited.

| Category | Discovery | Recovery checks | After retry | Disputed |
|---|---|---:|---:|---:|
| UPSC | Partial | 11 | 11 | 0 |
| SSC | Success | 18 | 18 | 0 |
| Railway | Incomplete | 2,075 | 2,075 | 5 |
| Banking | Partial | 4,585 | 4,609 | 0 |
| APPSC | Success | 5,488 | 5,488 | 13 |

UPSC advertisements 15 and 16 matched across the CMS and RSS while PDF access remained restricted. SBI careers and both PO PDF locations returned 404 on the applicable checks. The JE document was the known FAQ. The detailed notice and first amendment were denied and the second amendment on the same host was skipped. Six other Railway annexures matched their originals. All [18 disputed cells](core-scheduled-verification.md) retained their previous identities. No allocations were inferred.

Local preflight and idle sleep prevention are now enabled for this workstation. The Windows thread requests system availability while the job runs, releases it on exit and leaves display and permanent power settings alone. Explicit sleep, lid closure or a reboot can still interrupt it. Supplemental groups now retry once after 60 seconds only when every observation failed with a DNS or network error. Original attempts are kept separately. All 195 focused tests passed, and 100 protected artifacts and four working versions passed integrity verification. A subsequent automatic run is still needed to validate the new safeguards together.

## Windows startup and failure handling

The local scheduled job uses the signed-in Windows account. The task can wake the machine and catch up after a missed trigger. It does not sign in a user. A user-local PostgreSQL installation may be stopped after a restart even when the scheduler is ready.

The development-only setting `GOVMATCH_DAILY_LOCAL_PG17=1` enables a preflight on Windows. The separate `GOVMATCH_DAILY_PREVENT_IDLE_SLEEP=1` enables the temporary sleep request. Both are off in the example configuration. The preflight applies only to the existing PostgreSQL 17 installation under the user's home directory with the configured endpoint `127.0.0.1:5432`. The check requires the expected version, a stopped cluster, no listener response and a loopback-only configuration before starting the server. A server already recovering receives time to complete recovery. The script does not initialize a database, delete PID files, reset WAL, change the Windows schedule or stop a running service.

Unexpected process errors produce a timestamped file under `logs/daily-failures` with the exception class and timing. The prior completed archive stays intact. A failed attempt cannot be verified using a stale receipt. Check the recorded Windows task result and application log together.

If the original attempt failed before ingestion, confirm the task is idle and the database has no unfinished attempts before running a recovery. Pass `--recovery-for` and the failed scheduler start as an offset-aware ISO timestamp to `scripts/daily_ingestion.py`. The new receipt includes `manual_recovery_for`. Verify a recovery separately with `--since`. The verifier rejects a recovery when `--task-start` is supplied, even if both timestamps are close together.

25 December 2026 · local development · [previous task verification and allocation evidence](core-scheduled-verification.md)

## Registered run

Windows started the registered task on demand at 20:59:56 IST. Its [archived receipt](../logs/daily-history/2026-12-25T15-36-34.239888+00-00.json) finished at 21:06:34 and matched the current receipt byte for byte. All 25 controls passed, 12,197 availability checks had definite answers, and the 18 unresolved cells exactly matched the previous successful evidence audit. There were no new notifications, unfinished attempts or decisions on pending core notices. All 86 pending document hashes matched. Existing result and decision history counts remained 107 each.

| Category | Discovery | Definite checks | Outstanding |
|---|---|---:|---|
| UPSC | Partial | 7 | Advertisements 15 and 16 recorded. PDF access restricted and an exam attachment missing. |
| SSC | Successful | 18 | No failed checks. |
| Railway | Incomplete | 2,075 | Regional feeds blocked. Six original schedules verified. JE FAQ only. Five Ranchi checks withheld. |
| Banking | Partial | 4,609 | IBPS succeeded and the SBI Rajbhasha listing matched. SBI careers returned 404. Bank of Baroda blocked. |
| APPSC | Successful | 5,488 | Nine GST cells and four Forest Beat Officer subgroups still require clarification. |

The overall task returned 1 because discovery was incomplete. Windows reported Ready with the next automatic trigger at 08:00 IST on 26 December. This run verified the registered action and account, not the next timer event. The source-level delayed retry was tested with simulated outages. This run did not require it.

## Monitoring changes

- The daily job retries an enabled source once after 60 seconds when its only errors were network or DNS failures and it created no notices. A failed attempt remains in the ingestion history. The daily report records the source and retry outcome. The recovery logic never retries policy denials, throttling, layout failures or missing pages.
- Each receipt keeps a compact comparison snapshot. It preserves the last reported registration dates, Railway file hashes, RSS entries and listing links across gaps. These observations are used for changes only. Eligibility uses current evidence, never the comparison snapshot. A newly published page can still require review even when a prior page was accessible.
- The [UPSC CMS listing](https://cms.upsc.gov.in/advertisements/) exposes the posting date, English and Hindi attachment links and file sizes. The collector records these fields, checks the pairing of language editions and detects changes even when the English URL stays the same. Sizes are indicators only. Both language links use the restricted document host. The available-until field supplied no reliable closing date.
- The [IBPS homepage](https://www.ibps.in/) now supplies SBI registration leads without a hardcoded campaign list. The adapter accepts explicit SBI recruitment labels, an opening date and exact public IBPS registration paths. It checks the observed opening date, registration identifier and closing date. It limits new lookups to ten per run and flags unmatched leads. New leads cannot generate eligibility rules. The [Rajbhasha campaign](https://ibpsreg.ibps.in/sbirajmoct26/) is an example of a matching lead. Previously known registrations remain separately monitored.
- The JE watcher checks the [regional detailed notice](https://www.rrbthiruvananthapuram.gov.in/assets/pdf/Detailed_CEN_04_20262.pdf) and two central amendment links. Their paths were identified through external listings. No dates or allocations are trusted from filenames. In particular the second link contains 2024 despite the 2026 CEN. The [direct probe](../logs/railway-je-issuer-review.json) recorded unavailable policies on both hosts. The watcher skipped the second request to the denied central host. If access returns, a complete PDF must identify the CEN, post family and correct annexure or amendment. Any match requires review. This new watcher was tested separately from the registered task already underway.

## Checks

### Follow-up on 25 December

The [APPSC portal](https://portal-psc.ap.gov.in/) returned 31 documents including the [23 October forest errata](https://psc.ap.gov.in/Documents/NotificationDocuments/Errata_FSO_FBO.pdf). The collector now recognizes errata and retains the specific forest correction outside the rolling window. Its SHA-256 is `2ed22954ddeb9ec286e1062b172b1a62065cd7993d9f2228f73223faf0a5db2b`. Local pending record 162 is review evidence only. Paragraph 5.2 keeps five years for SC, ST, BC and EWS and removes service rows 2–5 in notices 17 and 18/2026. The independent service check requires the verified correction. It does not decide overall eligibility.

After staging, 87 of 87 pending document hashes matched. The five-category evidence rebuild had no rebuild failures, 12,197 definite checks and 18 unresolved cells. Nine GST, four Forest Beat Officer and five Ranchi cells remain withheld. There were zero unfinished runs and zero eligibility results for pending core records. Result and decision history counts both remained 107.

The [issuer recheck](../logs/issuer-recheck-2026-12-25T15-42-10.826115+00-00.json) recorded UPSC listing access with restricted PDF access, missing SBI pages, five registration-only observations and no PO verification. The JE file was still an FAQ. The detailed schedule and first amendment were unavailable. The second amendment shared the restricted host and was skipped.

For the next trigger, pass `--since 2026-12-26T08:00:00+05:30` and `--task-start` with the actual Windows LastRunTime including its offset. Both task and receipt must start within the requested period. The receipt must start within two minutes of the scheduler and finish after starting. The previous receipt passed its own timestamp check and was rejected for the next window. The Windows Task Scheduler Operational log was disabled. Matching timestamps alone cannot establish whether the trigger was automatic. The signed-in local account and running machine are required.

### Late evening source recheck and comparison

The [23:52 IST issuer probe](../logs/issuer-recheck-2026-12-25T18-22-03.905595+00-00.json) retrieved the UPSC CMS listing, APPSC and IBPS directories. UPSC document access was denied. SBI careers and the PO document returned HTTP 404. The five readable IBPS campaign pages linked to application guidance. None supplied the advertisement. The PO registration page remained unavailable.

The regional Railway archives at Secunderabad, Chandigarh and Ranchi denied automated access. The direct JE file still matched the FAQ hash. The issuer denied the detailed notice and first amendment requests. The second amendment used the same restricted host and was skipped. A newly readable document with the wrong or uncertain identity now triggers manual review. A changed document on a different CEN no longer suppresses the JE check when the host remains accessible.

The receipt verifier compares the preceding archive named in `compared_with` by scope, role, category and all unit and claim fields. On the 21:06 receipt all 18 matched the 20:39 receipt. A cell missing from the new run is reported as `no_longer_observed`, never automatically resolved. New or disappeared cells and unavailable referenced baselines require review. The exit code also remains nonzero for incomplete discovery. The verifier reports the actual UPSC, SBI and JE evidence captured by that run. The separate issuer probe above does not amend an earlier receipt.

All 185 focused tests passed in isolated PostgreSQL. The next Windows trigger remained scheduled for 26 December at 08:00 IST. No manual execution was started during this recheck.

### 26 December before the timer

At 00:13 IST the [publisher checks](../logs/publisher-evidence-2026-12-25T18-43-15.410738+00-00.json) matched UPSC advertisements 15 and 16/2026 across the CMS and RSS listings. This confirms their links only. A conflicting English URL for advertisement 16 now withholds its indexed reference. The [issuer probe](../logs/issuer-recheck-2026-12-25T18-41-36.330327+00-00.json) still reported denial at the PDF host.

The SBI careers listing and both published PO PDF locations returned HTTP 404, including the [alternate SBI document](https://sbi.bank.in/csfile/18062026_1_Detailed_Adv.2026.pdf). When the careers source fails with only a 404, the daily monitor checks the indexed PDF and tries the alternate only after another 404. It stops on policy or transport errors. A readable PDF requires human review regardless of the identity check. It cannot create a candidate decision.

The latest local evidence rebuild checked all five categories against the previous archive. The 25 controls passed. The same 18 cells remained unresolved alongside 12,197 definite checks. This was a read-only rebuild, separate from the 08:00 IST trigger. The 187 focused tests passed in an isolated database.

### 26 December 00:34 IST reference rebuild

The [indexed UPSC advertisement 15/2026, page 1](https://www.upsc.gov.in/uploads/2026/12/AdvtNo-15-2026-Engl-111226.pdf#page=1) lists four UR, one EWS, two OBC and one SC vacancy for Assistant Legislative Counsel 26121501212. The single horizontal PwBD position is included in the eight. The independent staff audit now checks these four categories when the official CMS or RSS entry matches the reviewed edition. A disagreement withholds that edition independently of advertisement 16. The candidate service still evaluates the legal qualification and service routes.

The read-only replay against the 25 December archive recorded 11 UPSC, 18 SSC, 2,075 Railway, 4,609 Banking and 5,488 APPSC definite checks, totaling 12,201. All 25 controls passed. The 18 disputed cells matched the prior archive exactly. The [new source probe](../logs/issuer-recheck-2026-12-25T19-03-53.727554+00-00.json) did not supply a corrected roster or a verified JE schedule. All 188 focused PostgreSQL tests passed.

These figures are a pre-run comparison point. The 08:00 timer requires its own timestamped Windows record and matching archive.

### Earlier regression runs

The focused PostgreSQL run passed 180 tests, followed by 65 overlapping tests including the JE monitor. Ruff and Git whitespace checks passed. The integrity command verified 100 protected files and four working versions. The 744 golden and 527 supplemental comparisons matched the existing v2 difference baseline.

Run `python scripts/verify_daily_receipt.py --since <ISO-timestamp-with-offset>` for the latest execution. The overall exit status remains nonzero when upstream coverage is incomplete. The scheduler still runs using the signed-in local account. No external email, approval or publication is part of this job.
