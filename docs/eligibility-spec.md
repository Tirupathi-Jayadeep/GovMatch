# GovMatch Eligibility Engine Specification

This specification defines the deterministic evaluation rules, verdict contracts, and relaxation mathematics implemented by the GovMatch Eligibility Engine.

---

## 1. The Three-State Verdict Contract (ADR-0001)

Every recruitment post evaluated for a candidate profile produces one of three distinct verdicts:

| Verdict | Internal Enum | Condition | Candidate Action |
|:---|:---:|:---|:---|
| **Eligible** | `eligible` | Every mandatory criterion (age, education, discipline, category, gender, state, cut-off date) is **Known**, confidence is **High**, and candidate strictly satisfies every threshold. | Candidate is eligible to apply. |
| **Check Required** | `check` | At least one relevant criterion is **Unknown**, unparsed, ambiguous, or the candidate's profile is incomplete, or post is flagged `needs_review`. | Candidate must manually read the official notification clause before applying. |
| **Not Eligible** | `not_eligible` | At least one hard criterion is definitively **Known to fail** (e.g. candidate is over-age after all relaxations, or candidate lacks minimum degree rank). | Candidate should not apply. |

> [!IMPORTANT]
> **Golden Rule of GovMatch**: `Unknown` on either side of the evaluation always yields `Check Required`. `Unknown` is **never** `Eligible`.

---

## 2. Age Evaluation & Cut-Off Date Calculation

1. **Cut-Off Date Anchoring**:
   - Completed age is calculated precisely as of the notification's stated cut-off date (`age_cutoff_date`), **never** against today's date.
   - If `age_cutoff_date` is omitted or unparsed, the evaluation defaults to `check`.
2. **Formula**:
   $$\text{Age} = \text{CutOffYear} - \text{DOBYear} - (1 \text{ if } (\text{CutOffMonth}, \text{CutOffDay}) < (\text{DOBMonth}, \text{DOBDay}) \text{ else } 0)$$
3. **Category Relaxations (DoPT O.M. 15012/1/2003-Estt.(D))**:
   - **General (Unreserved)**: $+0$ years
   - **OBC (Non-Creamy Layer)**: $+3$ years
   - **SC / ST**: $+5$ years
   - **PwD (General)**: $+10$ years
   - **PwD (OBC)**: $+13$ years (cumulative: $3 + 10$)
   - **PwD (SC/ST)**: $+15$ years (cumulative: $5 + 10$)
   - **Ex-Servicemen**: Service duration $+ 3$ years

Boundary Rule: A candidate exactly on the maximum age limit on the cut-off date is eligible. A candidate one day older than the permissible maximum fails.

---

## 3. Ordered Education Ladder (ADR-0002)

Educational qualifications are structured hierarchically into numeric ranks:

```mermaid
flowchart TD
    D["Rank 6: Doctorate (Ph.D., M.Phil)"]
    M["Rank 5: Master's Degree (M.Tech, M.Sc, M.Com, M.A., M.B.A., M.C.A.)"]
    B["Rank 4: Bachelor's Degree (B.Tech, B.E., B.Sc, B.Com, B.A., B.C.A.)"]
    Dip["Rank 3: Diploma / Polytechnic / ITI"]
    HSC["Rank 2: 12th / Intermediate (10+2, HSC, Senior Secondary)"]
    SSC["Rank 1: 10th / Secondary (Matriculation, SSLC)"]

    D --> M
    M --> B
    B --> Dip
    Dip --> HSC
    HSC --> SSC
```

### Ladder Rules:
- **General Threshold Satisfaction**: If candidate rank $R_{\text{candidate}} \ge R_{\text{required}}$, the education level requirement passes.
- **Discipline Specialization**: Specialized professions (e.g. MBBS, LLB, CA, MCA) require explicit discipline validation and cannot be satisfied by an unrelated general degree.
- **Missing Qualification**: If candidate education level is unset, the engine returns `Check Required`, never `Not Eligible`.

---

## 4. Marks & Percentage Conversion

1. **Standard Aggregate Percentage**: Candidate aggregate marks must meet or exceed `post.min_percentage`.
2. **CGPA Conversion**: Where a candidate enters CGPA on a 10-point scale without percentage, GovMatch converts via standard AICTE/CBSE formula:
   $$\text{Percentage} = \text{CGPA} \times 9.5$$
3. **Reservation Quota Exclusion**: Quota percentages (e.g. 27% OBC, 40% benchmark disability) are explicitly excluded from qualifying marks.

---

## 5. Worked Examples

### Case A: Eligible
- Post: IBPS Clerk, Age Limit: 20–28 as on 01.07.2026, Required: Bachelor's Degree.
- Candidate: Age 29, Category OBC (+3 yrs $\to$ max 31), Degree: M.Sc (Ladder Rank 5 $\ge$ 4).
- Result: **Eligible**.

### Case B: Check Required (Missing Cut-Off Date)
- Post: SSC Selection Post, Age Limit: 18–30, Required: 12th Pass, Cut-off date not parsed from circular.
- Candidate: Age 25, 12th Pass.
- Result: **Check Required** (Reason: Cut-off date unverified in circular).

### Case C: Not Eligible (Hard Failure)
- Post: RRB Junior Engineer, Age Limit: 18–33 as on 01.01.2026, Required: Diploma or B.Tech.
- Candidate: Age 37, Category General (Max 33).
- Result: **Not Eligible** (Reason: Age exceeds maximum limit by 4 years).

