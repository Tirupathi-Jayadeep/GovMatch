# GovMatch — Test Execution & Verification Log

**Project:** GovMatch  
**Last Run:** 2026-11-06 16:53:11  
**Baseline Result:** 92 passed, 0 failed in 93.68s (100% pass rate)

---

## 1. Test Suite Summary Table

| Test Suite File | Test Count | Status | Execution Time | Coverage Area |
| :--- | :--- | :--- | :--- | :--- |
| `tests/test_alerts_and_apply.py` | 3 | PASSED | ~2.5s | Alerts page, single/all dismiss, settings engine status |
| `tests/test_applied_dashboard.py` | 3 | PASSED | ~3.0s | Applied tab, post description display, status updates |
| `tests/test_audit_gap_closure.py` | 16 | PASSED | ~18.0s | Independent audit gap closure verification cases 1-16 |
| `tests/test_auth.py` | 3 | PASSED | ~3.5s | Auth forms, email login flow, invalid password rejection |
| `tests/test_engine.py` | 7 | PASSED | ~4.5s | Age cutoff, degree aliases, branch matching, relaxation |
| `tests/test_ingestion.py` | 9 | PASSED | ~12.0s | Scrapers (SSC/IBPS/RRB/TNPSC), PyMuPDF, corrigendum |
| `tests/test_phase0_security_regression.py` | 7 | PASSED | ~6.0s | Admin role gating, unsafe URLs, XSS autoescape, D1 |
| `tests/test_phase1_auth_isolation.py` | 8 | PASSED | ~12.0s | Profile data isolation, OAuth state CSRF, session revocation, production secret validation, release packaging exclusion |
| `tests/test_phase2_engine_soundness.py` | 7 | PASSED | ~8.0s | Education ladder, regex word boundaries, criteria hash |
| `tests/test_phase3_ingestion_integrity.py` | 8 | PASSED | ~9.5s | Acronym contexts, deadline caps, scraper TLS, rollback |
| `tests/test_phase4_operations_and_quality.py` | 5 | PASSED | ~5.0s | Unique constraints, migrations, IST timezone, review queue |
| `tests/test_routes.py` | 8 | PASSED | ~7.5s | Dashboard filters, education/sector tabs, profile endpoints |
| `tests/test_settings_and_auth.py` | 10 | PASSED | ~8.0s | Password change, 2FA toggle, signout all, role authorization |
| **Total** | **94** | **ALL PASSED** | **~96s** | **100% Test Suite Health** |

---

## 2. Regression Run History

* **Baseline (Step 0):** 92 passed, 0 failed (2026-11-06)
* **Phase 1 Verification:** 94 passed, 0 failed (2026-11-06) — Added production secret validation and release packaging exclusion tests.
