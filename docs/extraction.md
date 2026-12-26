# GovMatch Ingestion & Extraction Guide

This guide details the notification ingestion pipeline, regex heuristics, text extraction patterns, confidence rating system, and instructions for adding new recruitment sources.

---

## 1. Pipeline Stages

```
1. Scraper Discovery
   └── Poll official listing portal -> Find new circular PDFs
2. Document Classification
   └── Classify document: notification | corrigendum | result | admit_card
3. PDF Download & Validation
   └── Check TLS -> Check %PDF magic bytes -> Verify file size < 50MB
4. Text & Table Extraction
   └── PyMuPDF text rendering -> Extract raw text & tables
5. Criteria Parsing
   └── Age ranges -> Cut-off dates -> Education ladder -> Relaxations
6. Review Queue Flagging
   └── If ambiguous -> confidence = "low", needs_review = True
```

---

## 2. Text Parsing Patterns & Heuristics

### Age Range & Cut-off Dates
- **Context-Anchored Age**: Looks for "Age as on dd.mm.yyyy" or "Crucial date for age calculation: dd/mm/yyyy".
- **Age Limits**: Parsed via bounded ranges such as `Between (\d{2}) and (\d{2}) years` or `Minimum (\d{2}) years, Maximum (\d{2}) years`.
- **Validation**: Rejects invalid inverted bounds where $\text{min} \ge \text{max}$.

### Qualification & Acronym Matching
- **Case-Sensitive Dotted Acronyms**: Patterns like `B\.E\.`, `M\.E\.`, `B\.A\.` require explicit education context (e.g. "degree in", "qualification:", "possessing a") or dotted capitalization to prevent false positive matches against ordinary words like "be", "me", "a".
- **Reservation Quota Exclusions**: Generic percentages preceded or followed by reservation terms (`reservation`, `quota`, `pwd`, `benchmark`, `disability`, `obc`, `sc`, `st`) are stripped so they are never misidentified as minimum qualification marks.

---

## 3. Confidence Rules & Human-in-the-Loop

GovMatch assigns confidence ratings to each extracted post:

| Confidence | Criteria | System Behavior |
|:---:|:---|:---|
| **High** | All core fields (post name, age range, cut-off date, degree ladder level) extracted cleanly from unambiguous context clauses. | Candidate verdicts can evaluate to `Eligible` if requirements are satisfied. |
| **Medium** | Post details extracted, but secondary criteria (e.g. specific experience wording or percentage) require verification. | Evaluates with caution; borderline clauses default to `Check Required`. |
| **Low** | Conflicting age limits found, cut-off date unparsed, or multiple post columns merged. | Sets `needs_review = True`. Verdicts are strictly capped at `Check Required` until an administrator approves the post in `/admin/review`. |

---

## 4. How to Add a New Recruitment Source

To add a new recruitment agency (e.g. UPSC, State PSC):

1. **Create Scraper Module**: Add `app/ingestion/scrapers/<source_name>.py` implementing `BaseScraper`:
   ```python
   class NewPortalScraper(BaseScraper):
       name = "StatePSC"
       base_url = "https://psc.state.gov.in"
       notifications_url = "https://psc.state.gov.in/recruitment"

       async def scrape_notifications(self) -> list[ScrapedNotification]:
           # 1. Fetch official portal with TLS enabled
           # 2. Extract title, PDF link, and published date
           # 3. Yield ScrapedNotification items
   ```
2. **Register in Pipeline**: Add the scraper instance to `app/ingestion/runner.py`.
3. **Seed Database Record**: Add the source to `app/seed.py` with official base and notifications URLs.
4. **Unit Test**: Create `tests/test_scraper_<source_name>.py` verifying discovery, PDF links, and document classification.

