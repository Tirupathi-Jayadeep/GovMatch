"""Database engine and session factory."""

from sqlalchemy import event, text
from sqlmodel import Session, SQLModel, create_engine

# SQLite database file in the project root
DATABASE_URL = "sqlite:///govmatch.db"

engine = create_engine(DATABASE_URL, echo=False)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Enforce foreign key constraints in SQLite (Finding E1)."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_and_tables():
    """Create all tables and perform lightweight backward-compatible migrations."""
    SQLModel.metadata.create_all(engine)
    with engine.begin() as conn:
        # Profiles migration
        result = conn.execute(text("PRAGMA table_info(profiles)"))
        cols = {row[1] for row in result.fetchall()}
        if cols:
            if "profile_name" not in cols:
                conn.execute(text("ALTER TABLE profiles ADD COLUMN profile_name VARCHAR(100) DEFAULT 'Primary Profile'"))
            if "full_name" not in cols:
                conn.execute(text("ALTER TABLE profiles ADD COLUMN full_name VARCHAR(100)"))
            if "is_active" not in cols:
                conn.execute(text("ALTER TABLE profiles ADD COLUMN is_active BOOLEAN DEFAULT 1"))
            if "user_id" not in cols:
                conn.execute(text("ALTER TABLE profiles ADD COLUMN user_id INTEGER REFERENCES users(id)"))

        # Posts migration
        res_posts = conn.execute(text("PRAGMA table_info(posts)"))
        post_cols = {row[1] for row in res_posts.fetchall()}
        if post_cols:
            if "description" not in post_cols:
                conn.execute(text("ALTER TABLE posts ADD COLUMN description TEXT"))
            if "confidence" not in post_cols:
                conn.execute(text("ALTER TABLE posts ADD COLUMN confidence VARCHAR(10)"))
            if "needs_review" not in post_cols:
                conn.execute(text("ALTER TABLE posts ADD COLUMN needs_review BOOLEAN DEFAULT 0"))
            if "source_clause" not in post_cols:
                conn.execute(text("ALTER TABLE posts ADD COLUMN source_clause TEXT"))
            if "source_page" not in post_cols:
                conn.execute(text("ALTER TABLE posts ADD COLUMN source_page INTEGER"))
            if "criteria_hash" not in post_cols:
                conn.execute(text("ALTER TABLE posts ADD COLUMN criteria_hash VARCHAR(64)"))

        # Alerts migration
        res_alerts = conn.execute(text("PRAGMA table_info(alerts)"))
        alert_cols = {row[1] for row in res_alerts.fetchall()}
        if alert_cols and "user_id" not in alert_cols:
            conn.execute(text("ALTER TABLE alerts ADD COLUMN user_id INTEGER REFERENCES users(id)"))

        # Eligibility results migration
        res_results = conn.execute(text("PRAGMA table_info(eligibility_results)"))
        res_cols = {row[1] for row in res_results.fetchall()}
        if res_cols:
            if "applied_on" not in res_cols:
                conn.execute(text("ALTER TABLE eligibility_results ADD COLUMN applied_on DATETIME"))
            if "application_ref" not in res_cols:
                conn.execute(text("ALTER TABLE eligibility_results ADD COLUMN application_ref VARCHAR(100)"))
            if "application_notes" not in res_cols:
                conn.execute(text("ALTER TABLE eligibility_results ADD COLUMN application_notes TEXT"))
            if "last_verified" not in res_cols:
                conn.execute(text("ALTER TABLE eligibility_results ADD COLUMN last_verified DATETIME"))
            if "criteria_hash" not in res_cols:
                conn.execute(text("ALTER TABLE eligibility_results ADD COLUMN criteria_hash VARCHAR(64)"))

        # Users migration
        res_users = conn.execute(text("PRAGMA table_info(users)"))
        user_cols = {row[1] for row in res_users.fetchall()}
        if user_cols:
            if "hashed_password" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN hashed_password VARCHAR(255)"))
            if "role" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(50) DEFAULT 'candidate'"))
            if "is_verified" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN is_verified BOOLEAN DEFAULT 1"))
            if "two_factor_enabled" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN two_factor_enabled BOOLEAN DEFAULT 0"))
            if "otp_code" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN otp_code VARCHAR(100)"))
            if "otp_purpose" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN otp_purpose VARCHAR(50) DEFAULT 'login'"))
            if "otp_expires_at" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN otp_expires_at DATETIME"))
            if "otp_last_sent_at" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN otp_last_sent_at DATETIME"))
            if "otp_attempts" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN otp_attempts INTEGER DEFAULT 0"))
            if "reset_token" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN reset_token VARCHAR(100)"))
            if "reset_token_expires_at" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN reset_token_expires_at DATETIME"))
            if "notification_pref_new_jobs" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN notification_pref_new_jobs BOOLEAN DEFAULT 1"))
            if "notification_pref_deadlines" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN notification_pref_deadlines VARCHAR(20) DEFAULT '3d'"))
            if "notification_pref_profile_updates" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN notification_pref_profile_updates BOOLEAN DEFAULT 1"))
            if "notification_pref_email" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN notification_pref_email BOOLEAN DEFAULT 1"))


def get_session():
    """Yield a new session per request."""
    with Session(engine) as session:
        yield session
