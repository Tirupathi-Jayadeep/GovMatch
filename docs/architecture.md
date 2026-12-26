# GovMatch Architecture Overview

GovMatch is a deterministic eligibility engine and recruitment notification tracker designed for Indian government job aspirants (SSC, RRB, IBPS, TNPSC, UPSC).

Instead of functioning as a link aggregator, GovMatch computes exact candidate eligibility against official circular clauses.

---

## 1. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Sources["Official Portals"]
        SSC["SSC (ssc.gov.in)"]
        RRB["RRB (rrcb.gov.in)"]
        IBPS["IBPS (ibps.in)"]
        TNPSC["TNPSC (tnpsc.gov.in)"]
    end

    subgraph Ingestion["Ingestion Pipeline"]
        Scrapers["Scrapers & Change Detectors"]
        Downloader["PDF Downloader (TLS + Magic Byte)"]
        Extractor["PyMuPDF & Rule Extractor"]
        Classifier["Doc Type Classifier"]
        ReviewQueue["Human Review Queue (needs_review)"]
    end

    subgraph CoreEngine["Core Processing"]
        Engine["Eligibility Engine (ADR-0001, ADR-0002)"]
        Hasher["Criteria Hasher (SHA-256)"]
        Timezone["Asia/Kolkata Evaluator"]
    end

    subgraph Storage["Database (SQLite / PostgreSQL)"]
        DB[(SQLModel / Alembic)]
    end

    subgraph Presentation["FastAPI & HTMX Interface"]
        Auth["Auth & Session Gate (UserSession)"]
        Dash["Candidate Dashboard & Workbench"]
        Alerts["In-App & Email Alerts"]
        Admin["Admin Oversight & Review Queue"]
    end

    Sources --> Scrapers
    Scrapers --> Classifier
    Classifier --> Downloader
    Downloader --> Extractor
    Extractor --> ReviewQueue
    ReviewQueue --> Engine
    Extractor --> Engine
    Engine --> Hasher
    Hasher --> DB
    Timezone --> Engine
    DB <--> Dash
    DB <--> Alerts
    DB <--> Admin
    Auth --> Dash
```

---

## 2. Ingestion & Extraction Workflow

1. **Scraping & Discovery (`app/ingestion/scrapers/`)**:
   - Change detectors run periodically against official recruitment pages.
   - Restricts requests to allowed domains (`*.gov.in`, `*.nic.in`, `ibps.in`).
   - Documents are classified using `app/ingestion/classifier.py` (`notification`, `corrigendum`, `result`, `admit_card`). Non-notification documents (results/cards) are skipped.
2. **Secure Fetching & Validation (`app/ingestion/pdf.py`)**:
   - Strict TLS certificate verification (`verify=True`).
   - Magic byte verification: validates `%PDF-` header before disk persistence.
   - Enforces a 50MB file size ceiling.
3. **Structured Rule Extraction (`app/ingestion/llm_extractor.py`)**:
   - Parses multi-post structures without arbitrary caps.
   - Extracts age limits, cut-off dates ("Age as on dd.mm.yyyy"), educational qualifications, reservation exclusions, and raw source clauses.
   - Posts with ambiguous criteria are tagged with `confidence = "low"` and `needs_review = True`.
4. **Human Review Queue (`/admin/review`)**:
   - Administrators inspect flagged posts, verify criteria against official PDFs, and approve verified posts to elevate confidence to `high`.

---

## 3. Eligibility Engine (Deterministic Three-State Verdicts)

GovMatch operates on a strict three-state contract:

```mermaid
stateDiagram-v2
    [*] --> Evaluating

    Evaluating --> NotEligible: Known Hard Failure (Age > Cut-off, Deficit Ladder Rank)
    Evaluating --> Check: Unknown Criteria or Profile Incomplete or needs_review
    Evaluating --> Eligible: All Criteria Known & High Confidence & Thresholds Met

    NotEligible --> [*]
    Check --> [*]
    Eligible --> [*]
```

- **Eligible**: All criteria (age, qualification, category, gender, state, cut-off date) are explicitly verified and passed with high confidence.
- **Check Required**: Any criterion is missing, incomplete, or marked `needs_review`. **Unknown is never Eligible** (ADR-0001).
- **Not Eligible**: At least one hard criterion is definitively failed.

---

## 4. Multi-Tenant Security & Isolation

- Every user session is server-verifiable via `UserSession` in the database.
- Candidate profiles (`Profile`), eligibility calculations (`EligibilityResult`), and notification alerts (`Alert`) are isolated by `user_id`.
- SQLite connections automatically activate `PRAGMA foreign_keys = ON` to enforce referential integrity.

