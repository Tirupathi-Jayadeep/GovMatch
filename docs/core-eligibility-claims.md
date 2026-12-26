# Qualification and concession verification

See the [25 December roster and decision audit](core-roster-audit.md) for the latest checks.

## Local monitoring on 24 December 2026

The registered task ran on demand from 21:10:19 to 21:16:44 IST. Windows returned 1 because several sources remained unavailable. The 08:00 daily trigger remains enabled with missed-start recovery and requires the user to be signed in. The next run was scheduled for 25 December. The latest receipt is in `logs/daily-status.json` with an archived copy in `logs/daily-history`. See the [previous audit](core-eligibility-verification.md) for the earlier counts and recovery history.

All eight attempts ended, with no stale records. SSC, IBPS and APPSC succeeded. UPSC was partial, SBI returned 404, and RRB, North Eastern Railway and Bank of Baroda were blocked or unavailable. There were zero new notices. No publication, candidate decisions or email delivery occurred.

| Category | Check rows | Conditions now tested | Review still needed |
|---|---:|---|---|
| UPSC | 14 | Twelve Gazette drafts plus two advertisement roles. CDS degree alternatives and pilot licence window, CBI service grade, service duration and SC/ST maximum, NDA subjects, psychology experience, veterinary registration and category ceilings. | Primary PDFs and revisions, medical criteria, document deadlines, discretionary concessions and applicability. |
| SSC | 6 | Departmental cadre, service dates, CSSS cohort limits, certificate and roster facts. | The authority determines actual seats and relaxed selection standards under paragraphs 31–32 of the [departmental notice](https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/Notice_of_STENO-LDC_2026.pdf). MTS supplementary counts do not supply full rules. |
| Railway | 6 | Six FAQ editions. Central OBC list and certificate timing, disability proof dates and thresholds where specified. Section Controller suitability independent of seat reservation. NTPC graduate age and degree, Station Master graduation and LASIK. | CEN 07 and detailed CENs, exact relaxed DOB windows, vacancies, equivalences, post suitability and amendments. |
| Banking | 54 | 46 IBPS draft rows across editions and eight indexed SBI rows. Inclusive DOB relief, degree routes, marks, post-qualification experience, language and military alternatives, SBI apprentice window. | SBI PO unavailable. Direct SBI notices still returned 404. Confirm specialist age schedules, registration changes, service and certificate validity, language and state rosters. |
| APPSC | 88 | All drafts have at least one qualification or service check. Includes 31 lecturer marks screens, Group II degree subjects, engineering branches, forensic qualifications, mining diploma and vehicle licence routes. Community, selected service, disability and carried-seat concessions are separate. | Confirm district and zone, category roster, special service conditions, degree equivalence, subject methodology, language, physical requirements and individual exceptions. |

The **168 rows** comprise 152 reconstructed role checks from 32 detailed editions, ten indexed roles, and six FAQ screens. Another 54 supporting documents were classified. Editions may repeat roles. This is a count of evidence checks, not unique openings or completed eligibility decisions.

## Source controls

- The [UPSC listing](https://cms.upsc.gov.in/advertisements/) must point to the exact [advertisement 16/2026](https://www.upsc.gov.in/uploads/2026/12/AdvtNo-16-2026-Engl-241226.pdf). Its indexed text supplies the original conditions. The direct download remains restricted. The two entries are keyed by vacancy number and do not create notifications.
- The [SBI Junior Associates notice](https://sbi.bank.in/documents/77530/57941334/21082026_JA%2B2026%2B-%2BDetailed%2BAd%2B-%2BHindi.pdf/935be45b-8796-77d0-0701-eecc6ba02abe) is tied to [campaign 17](https://ibpsreg.ibps.in/sbijajul26/index.php) and its original registration dates. Campaign 16 is a different drive. Five matching SBI registrations were available this time. Any disappearing campaign loses its advisory rows. Indexed notices cannot establish that no later correction exists.
- The Railway Ministry's [NTPC graduate release](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2321873&lang=2&r=&reg=48) and [Station Master release](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2329071&lang=1&reg=48) supplement matched FAQ editions. The [Section Controller FAQ](https://www.rrbapply.gov.in/assets/forms/FAQ_ENGLISH_SECTION_CONTROLLER.pdf) distinguishes locomotor suitability from reservation. The detailed Station Master link and Bilaspur pages were denied by access policy. An unrelated district order was excluded.
- The current 86 stored document hashes matched. Comparison to the protected database snapshot found no previous row lost or altered. Strict integrity verification passed for 100 legacy artifacts and four working versions. All 1,852 protected files matched. Eligibility parity retained the prior v2 output and its known differences.

## Regression results

The scale-enabled Django suite started during development and passed 446 of 447 tests with one skip. After the final Railway additions, all 105 focused tests passed. The final read-only replay rebuilt 168 rows without evidence errors and exercised 13 synthetic examples across all five categories. Lint and Git whitespace checks passed.

## Running staff checks

Daily automation verifies evidence and rebuilds conditions without reading candidate profiles. For individual synthetic checks run `python manage.py verify_core_eligibility --details`, select keys present in that receipt, and use `python manage.py verify_core_eligibility --facts synthetic.json`. Example input follows.

```json
{
  "UPSC/16/2026/26121602126": {
    "category": "SC", "category_certificate": true, "dob": "1987-02-03",
    "scheduled_veterinary_qualification": true, "veterinary_registration": true
  },
  "CEN-03/2026": {
    "claim_pwbd": true, "railway_disability": "LD_OL",
    "disability_certificate": true, "disability_issued": "2026-08-15"
  },
  "130/1": {"engineering_degree": true, "engineering_branch": "mechanical", "amie_ab_branch": "civil"}
}
```

The input fields are defined in [ClaimFacts](../eligibility/core_relief.py) and [Facts](../eligibility/core_checks.py). Use verified facts specific to that role. Enter qualifying months by cutoff, marks on a 0–100 scale and document dates in ISO format. Use BC for AP state claims and OBC for central claims. A category certificate flag means a valid applicable certificate, and a roster flag requires independent vacancy evidence. Claims are supplied by the reviewer. The verifier cannot authenticate a document from a Boolean value.

Read each true, false or null as the result of one condition. Null means unverified or unresolved. A failed base age can coexist with a passing concession. Alternative routes must be read independently. Passing a maximum concession test does not establish that relief has been granted. A missing reserved seat does not disqualify a person from open competition. Every row still requires review.
