# ADR 0001: Unknown is Never Eligible (Verdict Contract)

## Status
Accepted

## Context
In GovMatch v0.1, missing data (such as missing qualifications, unknown cut-off dates, missing age limits, or missing gender restrictions in circulars or candidate profiles) frequently defaulted to `Eligible` or evaluated through lax fallbacks. For example, if a recruitment notification did not specify degree criteria or if extraction failed to capture the age limits, the engine defaulted candidate eligibility to `Eligible`.

For an official government recruitment platform, false-positive `Eligible` verdicts are catastrophic: candidates invest non-refundable application fees, prepare for examinations, and travel to testing centres only to face immediate rejection during document verification.

## Decision
We enforce a strict Three-State Verdict Engine Contract:
1. **Eligible (`eligible`)**: May only be awarded if and only if:
   - Every mandatory criterion (Age, Education, Category, State, Gender, Cut-Off Date) is explicitly **Known**;
   - Official extraction confidence is **High**;
   - The candidate's verified profile data satisfies every required threshold.
2. **Check Required (`check`)**: The mandatory verdict whenever **any** relevant criterion on either the candidate profile or the notification is **Unknown**, unparsed, ambiguous, or when cut-off dates or qualifications cannot be verified with high confidence.
3. **Not Eligible (`not_eligible`)**: Awarded whenever at least one hard criterion is **Known** to fail (e.g. age strictly exceeds maximum permissible cutoff, degree level is strictly below required minimum).

**Rule of Thumb:**
> `Unknown` on either side of the evaluation always yields `Check Required`. `Unknown` is **never** `Eligible`.

## Consequences
- **Positive:** Zero false `Eligible` verdicts. Candidates are never misled into believing they meet criteria when verification data is incomplete.
- **Negative:** A higher initial volume of recruitment posts will transition to `Check Required` until extraction pipelines and document coverage reach high confidence.
- **Follow-up:** Continuous improvement of table and text extraction from official notification PDFs to naturally convert `Check Required` posts to verified `Eligible` without relaxing safety constraints.

