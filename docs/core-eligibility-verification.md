# Core eligibility verification · 24 December 2026

See the [later qualification and concession audit](core-eligibility-claims.md) for the 21:16 IST receipt and expanded checks.

This update supersedes the counts in the [source recovery report](core-recovery-2026-12-24.md). See also [scope and architecture](core-recruitment-coverage.md) and [daily monitoring](core-monitoring-2026-12-24.md).

## Latest local run

Windows started the registered task on demand at 19:14:29 IST. It finished at 19:19:42 with exit 1 because coverage was incomplete. The daily 08:00 trigger fired automatically at 08:00:01 earlier today. It requires a signed-in session and catches up missed starts. The next scheduled start was 25 December at 08:00 IST. All eight source attempts finished. No stale runs remain. IBPS run 56 remains marked partial after the earlier repair.

| Category | Monitoring | Evidence and checks | Missing evidence |
|---|---|---|---|
| UPSC | Partial | 3 matched Gazette editions, 12 drafts. Includes NDA date and education checks. | Direct PDFs still restricted or unavailable, including the outstanding advertisement 16/2026. |
| SSC | Success | 90 board rows inspected, 5 documents including the [Grade C parent](https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/Notice_of_STENO-LDC_2026.pdf), 6 cadre drafts and 4 supplements. | Verify individual concessions, joining dates and contingent cadres. Counts alone cannot establish MTS eligibility. |
| Railway | Incomplete | 6 matched RRB Apply FAQs for CEN 03–06, 08 and 09. [Station Master](https://www.rrbapply.gov.in/assets/forms/FAQs_Station_Master_CEN_08_2026_English.pdf) checks include result timing and LASIK. | CEN 07 FAQ and NER returned 404. Board access remains restricted. Full detailed CENs and amendments are required. |
| Banking | Partial | 47 IBPS documents, 46 drafts and 38 supplements. Base DOB checks use the printed inclusive windows. 5 additional provisional SBI checks from 3 observed campaigns. | SBI primary returned 404. Baroda document access denied. No current registration evidence for security, Junior Associates or PO. |
| APPSC | Success | 31 documents, 88 drafts and 12 supplements. Includes the Royalty Inspector postgraduate waiver and corrected Group II code 05 age. | Individual exemptions, equivalences and reservations still require review. |

The 86 pending documents comprise 32 detailed editions and 54 supporting records. Of 152 role drafts, 48 are stored as structured posts and 104 reconstructed for review. Adding 6 FAQ and 5 indexed rows gives **163 check rows** across current and historical editions. These counts include repeated versions and do not measure unique openings or fully verified candidates.

### SBI evidence limits

Rules from indexed [security](https://sbi.bank.in/documents/77530/57941334/HN%2BSECURITY%2BSBI%2B-%2BCRPD-SCO-2026-27_28%2B-%2BHindi%2B%281%29.pdf/0badfcb4-7a93-b311-cd9f-6da105468b10), [fire](https://sbi.bank.in/documents/77530/57941334/HN%2BFIRE%2BSBI%2B-%2BCRPD-SCO-2026-27_29%2B-%2BHindi.pdf/a2c40cd3-10f7-bd2b-c63b-60dfa80be788), [data science](https://sbi.bank.in/documents/77530/57941334/20112026_Final_ADV_CRPD_SCO_2026-27_31.pdf/30ed8874-9669-c1eb-17bd-e8e4dfe534bb) and [Rajbhasha](https://sbi.bank.in/documents/77530/57941334/30112026_Detail_%2BADV_CRPD_SCO_2026_27_32.pdf/d805baf5-13d7-3374-429c-f72596f259b1) notices are advisory. The original files could not be retrieved for local validation. The [Rajbhasha registration page](https://ibpsreg.ibps.in/sbirajmoct26/index.php) showed 30 December versus 20 December in the indexed notice. Review amendments before relying on any changed deadline.

Replaying the 19:03:20 registration receipt against the same documents yielded 165 rows. Two security roles disappeared from the latest check because their registration was unavailable. Supplying that missing key was rejected. Earlier observations never fill a gap in a later run.

## Using the verifier

Daily monitoring records aggregate evidence checks in `logs/daily-status.json` under `eligibility_evidence`. Check category status and receipt time separately. An empty failures list means stored evidence passed validation. It does not guarantee complete discovery or current deadlines.

```powershell
python manage.py verify_core_eligibility
python manage.py verify_core_eligibility --details
python manage.py verify_core_eligibility --facts synthetic.json
```

Use keys from the latest details output. Local numeric keys pair the notification ID with the one-based reconstructed role position. Example synthetic input follows.

```json
{
  "CEN-08/2026": {"qualification_date": "2026-11-26", "lasik": true},
  "154/1": {"bsc_geology": true, "qualifying_geology_masters": true, "relevant_months": 0}
}
```

Use completed qualifying months at the applicable cutoff. True and false refer only to the stated condition. Null indicates missing facts or unresolved review. Base age excludes personal concessions. Every row requires review, including rows where all tested conditions pass. The command does not query candidate profiles or save decisions.

## Verification

- Full Django run during implementation passed 428 of 429 tests with one skip. After final DOB and SBI changes all 86 focused tests passed. Retained suite passed 56 tests.
- Synthetic checks on all five categories confirmed the UPSC inclusive lower bound, SSC 35 versus 36 months, APPSC waiver, Railway late result and LASIK, IBPS one-day DOB exclusion, SBI language, fire and specialist experience. The archived receipt also exercised security rank and experience.
- All 86 stored PDF hashes matched. The pre-run PostgreSQL comparison found no earlier row lost or changed. New rows comprised 63 ingestion attempts, 86 notifications, 129 posts and 8 sources. No publication, real candidate evaluation or email delivery occurred.
- All 1,852 protected files matched. Strict legacy verification covered 100 artifacts and 4 working versions. Eligibility parity matched the existing v2 baseline with its known differences. Output SHA-256 was `7d8d75adf3e6cda24e332ce1523d0cd3556d72c5407a10d99e133848bf5dfc45`.

Next priorities are obtaining current primary notices through permitted official channels, reconciling amendments and completing role-specific qualifications and concessions before enabling candidate decisions.
