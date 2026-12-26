# ADR 0002: Ordered Education Ladder Hierarchy

## Status
Accepted

## Context
In government recruitment notifications across India (SSC, RRB, UPSC, State PSCs, Banking), minimum educational qualifications are prescribed as thresholds. Under standard administrative norms and judicial rulings:
1. Higher general qualifications fulfill or exceed lower general educational thresholds (e.g., a candidate holding a Bachelor's Degree or Master's Degree satisfies the minimum requirement for a post requiring 10th or 12th Pass).
2. Previously in GovMatch v0.1, string matching and isolated keyword checks resulted in "inverted education hierarchy" bugs (Audit Finding C1), where a candidate holding a higher degree (such as B.Tech or M.Tech) was disqualified or marked ineligible for lower-level posts (such as 10th/12th Pass Clerk positions).
3. Furthermore, specialized professional degrees (such as MBBS, LLB, CA, MCA) require specific discipline validation and cannot be satisfied purely by an unrelated general degree.

## Decision
We establish an **Ordered Education Ladder** with numeric ranks $1 \dots 6$:

| Rank | Level | Standard Qualifications / Aliases |
|:---:|:---|:---|
| **1** | 10th / Secondary | 10th, Matriculation, Secondary, SSLC, High School |
| **2** | 12th / Intermediate | 12th, Intermediate, Higher Secondary, Senior Secondary, 10+2, Plus Two, HSC |
| **3** | Diploma | Diploma, Polytechnic, ITI |
| **4** | Bachelor / Graduation | Bachelor's Degree, Graduation, B.Tech, B.E., B.Sc, B.Com, B.A., B.C.A., B.B.A. |
| **5** | Master / Post Graduation | Master's Degree, Post Graduation, M.Tech, M.E., M.Sc, M.Com, M.A., M.C.A., M.B.A. |
| **6** | Doctorate | Doctorate, Ph.D., M.Phil |

### Evaluation Rules:
1. **Ladder Hierarchy Satisfaction:** For general qualification criteria, if candidate ladder rank $R_{candidate} \ge R_{post}$, the education requirement is fulfilled (`passed = True`).
2. **Deficit Failure:** If $R_{candidate} < R_{post}$, the criterion strictly fails (`passed = False`).
3. **Specialized Degrees:** Where a post demands a specialized professional discipline (e.g. MCA, MBBS, LLB), candidate qualifications must directly match or specialize in that domain; holding an unrelated general degree does not satisfy the requirement.
4. **Missing Profile Data (ADR-0001):** If candidate educational qualification is missing or unparseable, the engine returns `Check Required` (`passed = None`), never `Eligible` or hard failure.

## Consequences
- **Positive:** Eliminates false disqualifications of over-qualified candidates for entry-level posts while maintaining strict discipline checks for technical/specialist posts.
- **Traceability:** Directly satisfies and closes Audit Findings C1 and C3 with 100% test coverage in `tests/test_phase2_engine_soundness.py`.

