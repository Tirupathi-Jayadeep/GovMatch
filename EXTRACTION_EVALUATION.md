# Historical extraction experiment

**The nine-field result below cannot establish GovMatch's current field accuracy.**
The original labels lack independent approval. The [development benchmark](docs/benchmark100.md)
measures routing and selected evidence on documents used for tuning. Use the
[review protocol](docs/extraction-validation.md) for a separate evaluation on unseen notices.

**Component:** Ingestion Pipeline (`app/ingestion/`)  
**Evaluation Script:** `scripts/evaluate_golden_set.py`  
**Dataset:** `data/golden_set.json`  
**Last Evaluated:** 2026-11-06  

---

## 1. Evaluation Methodology

Extraction quality is evaluated against a curated golden set of verified recruitment notifications across official bodies (IBPS, SSC, RRB, TNPSC).

Key metrics measured:
$$\text{Precision} = \frac{TP}{TP + FP}$$
$$\text{Recall} = \frac{TP}{TP + FN}$$
$$\text{F1 Score} = 2 \times \frac{\text{Precision} \times \text{Recall}}{\text{Precision} + \text{Recall}}$$

---

## 2. Current Benchmark Results

* **Total Evaluated Fields:** 9
* **Precision:** 100.0%
* **Recall:** 100.0%
* **F1 Score:** 100.0%

---

## 3. Planned Improvements (Phase 4)

1. Expand golden set from 3 to 10+ diverse circulars (scanned, multi-column, and complex tabular layouts).
2. Evaluate field-wise accuracy:
   * Post Name
   * Age Min / Age Max / Cutoff Date
   * Educational Qualification & Degree Ladder
   * Minimum Percentage / Marks
   * Experience duration and units
   * Reservation & PwD categories
3. Prevent table heading and column mixing.
4. Filter out sentence fragments from being recognized as post titles.

