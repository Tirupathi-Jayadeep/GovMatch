# ADR 0006: Multi-User Isolation, SQLite Foreign Keys, and Database Integrity

## Status
Accepted

## Context
In GovMatch v0.1:
1. **Single-User Data Leakage (A5):** Queries for candidate profiles and eligibility results fetched the first record in the table (`session.exec(select(CandidateProfile)).first()`) or used hardcoded demo IDs, leaking one user's profile and results to any logged-in user.
2. **Missing Unique Constraints & Foreign Keys (E1):** `EligibilityResult` had no unique constraint on `(profile_id, post_id)`, allowing duplicate calculation rows to accumulate. SQLite connections defaulted with foreign key enforcement disabled.
3. **Broken Migration Tooling (E2):** `alembic.ini` was misplaced, and Alembic was not wired to `SQLModel.metadata`, preventing reproducible automated schema migrations.
4. **Unvalidated Form Payloads (E4):** Form inputs were parsed without strict Pydantic models, allowing out-of-range dates, negative percentages, or invalid enums.

## Decision
1. **Multi-User Data Ownership & Scoped Queries:**
   - `CandidateProfile`, `EligibilityResult`, and `Alert` models require foreign key linkage `user_id` referencing `User.id`.
   - All database queries for user resources are strictly scoped by the authenticated user: `where(CandidateProfile.user_id == current_user.id)`.
   - Access to another user's profile returns HTTP 403 / 404.
2. **Database Integrity & Foreign Key Enforcement:**
   - Added `UniqueConstraint("profile_id", "post_id", name="uq_profile_post")` on `EligibilityResult` with `on_conflict_do_update` semantics.
   - Configured SQLite connection listener `PRAGMA foreign_keys=ON` on engine instantiation, ensuring referential integrity in both production and SQLite testing environments.
3. **Alembic Configuration & Migration Baseline:**
   - `alembic.ini` positioned at the project root pointing to `app/alembic`.
   - Configured `app/alembic/env.py` to import all models and bind `target_metadata = SQLModel.metadata`.
4. **Pydantic Form Validation:**
   - Dedicated schema models in `app/schemas/forms.py` enforce non-empty names, date of birth upper/lower bounds, and percentage validations ($0 \le \text{percentage} \le 100$).

## Consequences
- **Positive:** True multi-tenant user isolation; duplicate eligibility results prevented at database level; automated Alembic migration tracking.
- **Traceability:** Fully tested in `tests/test_phase1_auth_isolation.py` and `tests/test_phase4_operations_and_quality.py`.

