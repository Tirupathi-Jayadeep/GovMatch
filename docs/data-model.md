# GovMatch Data Model & Migrations

This document details the database schema, entity relationships, integrity constraints, and migration policies for GovMatch.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    User ||--o{ UserSession : has
    User ||--o| Profile : owns
    User ||--o{ Alert : receives
    Source ||--o{ Notification : publishes
    Notification ||--o{ Post : contains
    Profile ||--o{ EligibilityResult : evaluates
    Post ||--o{ EligibilityResult : targets

    User {
        int id PK
        string email UK
        string hashed_password
        string role
        boolean is_verified
        datetime created_at
    }

    UserSession {
        int id PK
        int user_id FK
        string session_token UK
        boolean is_active
        datetime expires_at
        datetime created_at
    }

    Profile {
        int id PK
        int user_id FK,UK
        string full_name
        date dob
        string gender
        string category
        boolean pwd
        boolean ex_serviceman
        string state
        string education_level
        string degree
        string branch
        float percentage
        int experience_years
    }

    Source {
        int id PK
        string name UK
        string base_url
        string notifications_url
        datetime last_checked
        boolean robots_ok
    }

    Notification {
        int id PK
        int source_id FK
        string title
        string url
        string pdf_path
        date published_on
        date last_date
        date age_cutoff_date
        string status
        datetime last_verified
        string criteria_hash
    }

    Post {
        int id PK
        int notification_id FK
        string post_name
        int vacancies
        string salary
        int age_min
        int age_max
        string required_degree
        string required_branch
        float min_percentage
        string experience
        string gender_restriction
        string state_restriction
        string source_clause
        string confidence
        boolean needs_review
    }

    EligibilityResult {
        int id PK
        int profile_id FK
        int post_id FK
        string verdict
        string reasons_json
        string quoted_clause
        string result_status
        datetime evaluated_at
        string criteria_hash
    }

    Alert {
        int id PK
        int user_id FK
        int post_id FK
        string alert_type
        string message
        boolean is_read
        datetime created_at
    }
```

---

## 2. Integrity Constraints & Foreign Keys

### Referential Integrity
- `PRAGMA foreign_keys = ON` is activated on all SQLite database connections.
- Deleting a `User` cascades to delete associated `UserSession`, `Profile`, and `Alert` records.
- Deleting a `Notification` cascades to delete its `Post` records.

### Unique Constraints
- `users(email)`: Ensures no duplicate account registration.
- `user_sessions(session_token)`: Ensures unique active session tokens.
- `profiles(user_id)`: Enforces 1:1 relationship between an authenticated user and their candidate profile.
- `eligibility_results(profile_id, post_id)`: Enforces uniqueness via constraint `uq_profile_post`. Prevents redundant calculations and race condition duplication.

---

## 3. Alembic Migration Policy

GovMatch manages schema migrations using Alembic with `alembic.ini` located at the project root and script environment configured in `app/alembic/env.py`.

### Migration Commands:

```powershell
# 1. Inspect current migration revision:
alembic current

# 2. Generate a new auto-detected migration:
alembic revision --autogenerate -m "describe_change"

# 3. Review the generated file in app/alembic/versions/
# Always verify that downgrade() correctly reverses upgrade()

# 4. Apply migrations:
alembic upgrade head

# 5. Roll back last migration (if needed):
alembic downgrade -1
```

> [!IMPORTANT]
> Never perform manual `ALTER TABLE` statements outside Alembic versions. All model changes in `app/models/` must be accompanied by a tested migration.

