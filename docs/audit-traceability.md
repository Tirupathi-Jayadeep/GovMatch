# GovMatch Audit Remediation Traceability Matrix

Based on GovMatch v0.1 Security and Integrity Audit (31 Oct 2026) and Audit Critique Remediation (04 Nov 2026).
**Status:** Verified Complete | **Closed:** 36/36 Findings Verified | **Test Suite:** 92 automated regression tests across 13 test suites (100% passing).

| Finding ID | Severity | Category | Description | Primary Regression Test Name | PR / Commit | Status |
|---|---|---|---|---|---|---|
| **A1** | Critical | Auth | `/auth/gmail-signin` backdoor unauthenticated shortcut | `test_A1_gmail_signin_shortcut_removed` | PR #1 (P0) | Closed |
| **A2** | Critical | Auth | `get_or_create_default_candidate` / anonymous bypass of protected routes | `test_A2_anonymous_access_redirects_to_login` | PR #1 (P0) | Closed |
| **A3** | High | Auth | Password reset token security (SHA-256 hash storage, 15-min expiry, no session prefill) | `test_A3_reset_token_stored_hashed_and_single_use`, `test_12_password_reset_does_not_store_raw_token_in_session` | PR #1 (P0) / PR #5 | Closed |
| **A4** | High | Auth | Hardcoded `SESSION_SECRET` fallback and insecure cookie flags; production guard | `test_4_env_secret_differs_from_example`, `test_3_session_cookie_without_session_token_rejected` | PR #1 (P0) / PR #5 | Closed |
| **A5** | Critical | Auth | Multi-user database isolation leakage; missing `user_id` ownership on Profile and Alert | `test_A5_multi_user_profile_data_isolation`, `test_1_bob_cannot_access_alice_profile_via_download_data`, `test_2_anonymous_cannot_dismiss_alerts`, `test_11_orphan_profile_not_adopted_by_new_user` | PR #2 (P1) / PR #5 | Closed |
| **A6** | High | Auth | Role validation on notification creation; unsafe URL schemes (`javascript:`, `data:`, `file:`) | `test_A6_require_admin_on_notification_add`, `test_A6_reject_unsafe_urls` | PR #1 (P0) | Closed |
| **A7** | High | Auth | OTP brute-force resistance, SHA-256 storage, purpose binding, 30s cooldown | `test_otp_attempt_cap_persists_across_resend`, `test_13_otp_stored_as_sha256_hash_and_purpose_bound` | PR #2 (P1) / PR #5 | Closed |
| **A8** | High | Auth | Google OAuth state verification & email verification enforcement | `test_A8_oauth_state_csrF_protection` | PR #2 (P1) / PR #5 | Closed |
| **A9** | High | Auth | Mandatory server-side session token verification & instant database revocation | `test_session_revocation_invalidates_immediately`, `test_3_session_cookie_without_session_token_rejected` | PR #2 (P1) / PR #5 | Closed |
| **A10** | Medium | Auth | Account enumeration timing resistance & uniform 303 responses; 128-char max | `test_registration_forgot_password_uniform_response` | PR #2 (P1) / PR #5 | Closed |
| **A11** | High | Auth | Origin-based CSRF protection, open redirect protection on `next_url`, status enum validation | `test_A11_open_redirect_rejected`, `test_15_csrf_cross_origin_mutating_request_blocked`, `test_form_models_validation` | PR #1 (P0) / PR #4 / PR #5 | Closed |
| **A12** | Medium | Auth | Email provider interface abstraction (`EmailService`) with Console/SMTP/Mock implementations | `test_A12_email_service_abstraction` | PR #2 (P1) | Closed |
| **B1** | Critical | Security | Jinja2 autoescape enabled (`select_autoescape`) preventing template XSS | `test_B1_jinja2_autoescape_escapes_html` | PR #1 (P0) | Closed |
| **C1** | Critical | Engine | Inverted education hierarchy and word collision (avoiding false matches on 'be', 'me') | `test_education_ladder_higher_degree_satisfies_lower`, `test_9_education_ladder_does_not_match_word_be`, `test_10_education_ladder_does_not_match_word_me` | PR #3 (P2) / PR #5 | Closed |
| **C2** | High | Engine | Regex substring false positives (e.g. `0 year` vs `10 years`, `Botany`/`Metallurgy` as `any`/`all`, month vs year parsing) | `test_regex_word_boundaries_experience_and_state`, `test_6_experience_units_parsed_months_vs_years`, `test_7_branch_word_boundaries_botany_metallurgy` | PR #3 (P2) / PR #5 | Closed |
| **C3** | Critical | Engine | Unknown qualification level treated as Eligible instead of Check (ADR-0001) | `test_unknown_education_returns_check`, `test_5_missing_post_degree_returns_check_never_eligible` | PR #3 (P2) / PR #5 | Closed |
| **C4** | High | Engine | DoPT age relaxation calculation (SC+PwD=15 vs 8); ESM military duration Check | `test_accurate_dopt_relaxations_and_boundary`, `test_16_ex_servicemen_and_sc_st_marks_relaxation` | PR #3 (P2) / PR #5 | Closed |
| **C5** | Medium | Engine | Incomplete candidate profile returns Check; CGPA & SC/ST marks relaxation evaluated | `test_incomplete_candidate_profile_returns_check`, `test_8_cgpa_without_percentage_returns_check`, `test_16_ex_servicemen_and_sc_st_marks_relaxation` | PR #3 (P2) / PR #5 | Closed |
| **C6** | High | Engine | Fabricated criteria clauses; verbatim source clause verification against notice text | `test_verbatim_source_clause_verification` | PR #3 (P2) / PR #5 | Closed |
| **C7** | Medium | Engine | Verdict staleness; criteria hashing; per-user preference-aware alert dispatch | `test_criteria_hash_and_corrigendum_invalidation` | PR #3 (P2) / PR #5 | Closed |
| **D1** | High | Ingestion | Invented defaults (fallback `18` min age, `30` max age, `Standard Govt Scale` backfilled & eliminated) | `test_D1_extractor_no_invented_age_or_salary_defaults` | PR #1 (P0) / PR #5 | Closed |
| **D2** | High | Ingestion | Age table extraction context without "Age as on" date parsing | `test_age_table_context_parsing` | PR #4 (P3) | Closed |
| **D3** | Medium | Ingestion | Case-insensitive single-letter qualification acronym matches | `test_qualification_acronym_context_check` | PR #4 (P3) | Closed |
| **D4** | High | Ingestion | Vacancy table parsing fallback cap of 5 posts; criteria attached globally | `test_multi_post_per_notification_parsing` | PR #4 (P3) | Closed |
| **D5** | Medium | Ingestion | Disability/reservation percentage mistakenly treated as qualification mark | `test_exclude_reservation_percentages_from_marks` | PR #4 (P3) | Closed |
| **D6** | High | Ingestion | Missing deadline and cut-off date treated as valid instead of Check | `test_missing_deadline_caps_verdict_at_check` | PR #4 (P3) | Closed |
| **D7** | High | Ingestion | Scraper network security: TLS verification enabled (`verify=True`), official GovMatch User-Agent, robots.txt check | `test_scraper_tls_and_magic_byte_validation` | PR #4 (P3) / PR #5 | Closed |
| **D8** | Medium | Ingestion | Ingestion URL allow-lists and document type classification | `test_document_type_classifier_and_url_filter` | PR #4 (P3) | Closed |
| **D9** | Medium | Ingestion | Ingestion crash handling, async thread offloading, transaction rollback | `test_ingestion_transaction_rollback_on_error` | PR #4 (P3) | Closed |
| **E1** | High | Data | DB unique constraint on `(profile_id, post_id)` and foreign keys enforced via SQLite pragmas | `test_unique_constraint_profile_post` | PR #5 (P4) | Closed |
| **E2** | Medium | Operations | Consolidated Alembic configuration at root, removed redundant `app/alembic.ini`, DB stamped to head | `test_alembic_migrations_up_to_date` | PR #5 (P4) | Closed |
| **E3** | Critical | Security | Exposed API keys, sanitized shipped SQLite database, updated `.gitignore` | `test_4_env_secret_differs_from_example` | PR #1 (P0) / PR #5 | Closed |
| **E4** | Medium | Quality | Strict Pydantic form validation on inputs with boundary conditions | `test_form_models_validation` | PR #5 (P4) | Closed |
| **E5** | Low | Operations | Restricted admin views to authorized admin accounts; safe verdict recalculation | `test_role_authorization_candidate_blocked_from_admin`, `test_admin_role_can_access_admin_settings`, `test_14_admin_post_approve_recalculates_verdicts_safely` | PR #1 (P0) / PR #5 | Closed |
| **E6** | Low | Quality | UTC vs Asia/Kolkata (`today_ist()`) timezone mismatch in deadlines and engines | `test_timezone_ist_evaluation` | PR #5 (P4) | Closed |
| **E7** | Medium | Quality | Flawed test assertions repaired; zero false-positive encoding | `test_percentage_and_cgpa_conversion` | PR #1 (P0) / PR #5 | Closed |

---

## Residual Limitations & Production Roadmap

1. **Database Backend**: Currently SQLite with `PRAGMA foreign_keys = ON`. Production deployment should transition to PostgreSQL for high-concurrency connection pooling.
2. **Distributed Rate Limiting**: In-memory and database-backed attempt counters with 30s cooldowns are active. Redis-backed `slowapi` limiter is recommended for horizontally scaled container instances.
3. **Asynchronous Background Processing**: PDF parsing uses `asyncio.to_thread`. High-volume scrapers should migrate to a dedicated Celery/ARQ worker queue.
