# GovMatch — Security Audit & Threat Model

**Application:** GovMatch  
**Target Environment:** Production Readiness  
**Initial Baseline Date:** 2026-11-06  

---

## 1. Threat Modeling & Security Posture Overview

| Domain | Control Description | Current Implementation | Planned Hardening |
| :--- | :--- | :--- | :--- |
| **Secret Management** | Protection of encryption keys, session cookies, API tokens | `.env` excluded from version control, 256-bit session secret | Enforce fatal startup refusal if default secret is used in production mode |
| **Packaging & Data Hygiene** | Prevent shipping database records, secrets, and caches | Clean build process required | Dedicated packaging script excluding `.env`, `*.db`, session stores |
| **Authentication & Sessions** | Multi-tenant session integrity & token enforcement | `UserSession` table with server-side validation | Session lifetime rotation, IP/account-based rate limiting |
| **CSRF Mitigation** | Prevent cross-site request forgery on mutating routes | Origin header validation | Full CSRF token protection for all HTML forms |
| **XSS & Content Security** | Guard against script injection and unsafe script execution | Jinja2 autoescape (`select_autoescape`) | Eliminate inline scripts, move to static JS, enforce strict CSP |
| **Access Control (IDOR)** | Strict multi-tenant user profile and result scoping | `user_id` scoped queries on all models | Continuous IDOR regression tests across all candidate and admin routes |
| **Engine Integrity (ADR-0001)** | Guard against false-positive eligibility | "Unknown is never Eligible" contract | Low-confidence criteria capped at `Check` rather than rejecting candidates |

---

## 2. Vulnerability Log & Verification Status

* **VULN-01 (Packaging Secret & Database Leakage):** VERIFIED FIXED (Dedicated release packaging script strictly excluding `.env`, `*.db`, session files, and virtualenvs; test verified)
* **VULN-02 (Production Secret Validation):** VERIFIED FIXED (Strict startup refusal if `SESSION_SECRET` is missing, under 32 characters, or default in `ENVIRONMENT=production`; test verified)
* **VULN-03 (CSRF Form Protection):** NOT STARTED (Phase 2)
* **VULN-04 (Brute-Force Rate Limiting):** NOT STARTED (Phase 2)
* **VULN-05 (CSP Inline Script Tightening):** NOT STARTED (Phase 2)
