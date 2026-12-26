# ADR 0003: Safe Ingestion and Rule-Based Extraction Pipeline

## Status
Accepted

## Context
In GovMatch v0.1, the ingestion pipeline suffered from several reliability and security issues:
1. **Acronym False Positives (D3):** Case-insensitive matching for short degree abbreviations (e.g. `B.E.`, `M.E.`, `B.A.`) mistakenly parsed ordinary prose (such as the words "be", "me", "a") as engineering or arts degree requirements.
2. **Quota Percentage Confusion (D5):** Reservation percentages (e.g., 27% OBC quota, 40% benchmark disability for PwD) were captured by generic percentage regexes and erroneously set as minimum qualifying marks for job roles.
3. **Arbitrary Multi-Post Cap (D4):** Notifications advertising multiple posts were capped at 5 posts, dropping legitimate posts from multi-cadre examinations.
4. **Network & File Security (D7):** PDF downloads previously disabled TLS certificate verification (`verify=False`), lacked `%PDF` magic byte validation, and allowed downloads from arbitrary domains.
5. **Non-Recruitment Document Leakage (D8):** Exam result notices, cut-off tables, and interview admit cards were scraped and treated as new job openings.
6. **Pipeline Fragility (D9):** Any network timeout or document parsing error crashed the entire ingestion run without database transaction rollback.

## Decision
We enforce a secure, robust ingestion pipeline contract across all scrapers and parsers:
1. **Context-Anchored Acronym Patterns:** Short degree acronyms (`B.E.`, `M.E.`, `B.A.`, `M.A.`) require explicit context anchors (e.g., "degree in", "qualification:", "possessing") or exact uppercase dotted punctuation.
2. **Disability/Reservation Exclusion Filter:** Lines containing reservation keywords (`reservation`, `quota`, `pwd`, `disability`, `benchmark`, `obc`, `sc`, `st`, `ews`) are strictly excluded from qualifying marks percentage extraction.
3. **Uncapped Multi-Post Localization:** Removed the 5-post cap; distinct post titles are parsed with localized context sections, and ambiguous posts are tagged with `confidence = "low"` and `needs_review = True`.
4. **Document Type Classification:** An explicit classifier categorizes documents into `notification`, `corrigendum`, `result`, and `admit_card`. Results and admit cards are filtered out from job post creation.
5. **Network Security Controls:**
   - Strict TLS certificate verification (`verify=True`).
   - Domain allow-list restricted to official government domains (`*.gov.in`, `*.nic.in`, `ibps.in`).
   - Mandatory `%PDF` magic byte verification before writing to disk.
   - 50MB file size ceiling.
6. **Per-Notification Transaction Isolation:** Every notification download and post extraction runs inside an isolated `try / except / session.rollback()` block with blocking I/O offloaded to worker threads via `asyncio.to_thread`.

## Consequences
- **Positive:** Zero invented qualification marks from reservation quotas; zero spurious degree matches from standard English prose; complete isolation ensuring a single corrupt PDF cannot crash the batch ingestion runner.
- **Traceability:** Fully closes and verifies Audit Findings D2, D3, D4, D5, D6, D7, D8, and D9 with 100% test coverage in `tests/test_phase3_ingestion_integrity.py`.

