"""Framework-independent legacy contracts retained from the mixed suites.

Bodies are copied unchanged from the archived source tests; databases are in-memory.
"""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.engine.eligibility import EligibilityEngine
from app.ingestion.llm_extractor import (
    extract_posts_fallback,
    _extract_age_range,
    _extract_age_cutoff_date,
    _extract_degree,
    _extract_percentage,
)
from app.models.notification import Notification
from app.models.post import Post
from app.models.profile import Profile
from app.models.eligibility_result import EligibilityResult
from app.schemas.forms import CandidateProfileForm, PasswordChangeForm, RegistrationForm
from app.timezone import now_ist, today_ist, to_ist, is_deadline_passed, format_ist


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_unique_constraint_profile_post(session: Session):
    """E1: Database enforces unique constraint on (profile_id, post_id); duplicate insertions fail."""
    # Create profile and post
    profile = Profile(dob=date(2000, 1, 1), full_name="Test Candidate")
    session.add(profile)
    session.flush()

    post = Post(notification_id=1, post_name="Junior Engineer")
    session.add(post)
    session.flush()

    # 1. First record succeeds
    res1 = EligibilityResult(
        profile_id=profile.id,
        post_id=post.id,
        verdict="eligible",
    )
    session.add(res1)
    session.commit()

    # 2. Second record with same (profile_id, post_id) violates unique constraint
    res2 = EligibilityResult(
        profile_id=profile.id,
        post_id=post.id,
        verdict="check",
    )
    session.add(res2)
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_alembic_migrations_up_to_date():
    """E2: Alembic configuration is located in repository root and targets SQLModel metadata."""
    root_ini = Path("alembic.ini")
    assert root_ini.exists(), "alembic.ini must exist in project root"
    content = root_ini.read_text(encoding="utf-8")
    assert "script_location = app/alembic" in content

    # Verify app/alembic/env.py configures target_metadata = SQLModel.metadata
    env_py = Path("app/alembic/env.py")
    assert env_py.exists()
    env_content = env_py.read_text(encoding="utf-8")
    assert "target_metadata = SQLModel.metadata" in env_content


def test_form_models_validation():
    """E4: Pydantic form models enforce ge/le, date ranges, and non-empty inputs."""
    today = date.today()

    # 1. Valid profile data passes
    valid_data = {
        "full_name": "Priya Sharma",
        "dob": date(today.year - 24, 5, 15),
        "gender": "Female",
        "category": "OBC",
        "percentage": 75.5,
        "cgpa": 7.9,
    }
    form = CandidateProfileForm(**valid_data)
    assert form.full_name == "Priya Sharma"
    assert form.percentage == 75.5

    # 2. Percentage out of bounds (> 100) -> ValidationError
    with pytest.raises(ValidationError) as exc_pct:
        CandidateProfileForm(
            full_name="Priya Sharma",
            dob=date(today.year - 24, 5, 15),
            percentage=105.0,
        )
    assert "percentage" in str(exc_pct.value)

    # 3. CGPA out of bounds (> 10) -> ValidationError
    with pytest.raises(ValidationError) as exc_cgpa:
        CandidateProfileForm(
            full_name="Priya Sharma",
            dob=date(today.year - 24, 5, 15),
            cgpa=11.5,
        )
    assert "cgpa" in str(exc_cgpa.value)

    # 4. DOB too young (< 15 years old) -> ValidationError
    with pytest.raises(ValidationError) as exc_dob:
        CandidateProfileForm(
            full_name="Priya Sharma",
            dob=date(today.year - 10, 1, 1),
        )
    assert "Date of birth" in str(exc_dob.value)

    # 5. Empty or whitespace name -> ValidationError
    with pytest.raises(ValidationError):
        CandidateProfileForm(
            full_name="   ",
            dob=date(today.year - 24, 5, 15),
        )

    # 6. Password mismatch -> ValidationError
    with pytest.raises(ValidationError):
        PasswordChangeForm(
            current_password="OldPassword123!",
            new_password="NewSecurePassword2026!",
            confirm_password="DifferentPassword!",
        )

    # 7. Invalid registration email format -> ValidationError
    with pytest.raises(ValidationError):
        RegistrationForm(
            full_name="Test User",
            email="notanemail",
            password="SecurePassword123!",
            confirm_password="SecurePassword123!",
        )


def test_timezone_ist_evaluation():
    """E6: Deadlines and timestamps evaluate accurately under Asia/Kolkata (IST)."""
    # 1. IST current time has UTC+5:30 offset
    current_ist = now_ist()
    assert current_ist.tzinfo is not None
    offset = current_ist.utcoffset()
    assert offset == timedelta(hours=5, minutes=30)

    # 2. Date conversion in IST
    utc_night = datetime(2026, 8, 1, 20, 0, 0, tzinfo=timezone.utc)
    # 20:00 UTC on Aug 1 is 01:30 AM IST on Aug 2
    converted_ist = to_ist(utc_night)
    assert converted_ist.day == 2
    assert converted_ist.month == 8
    assert converted_ist.hour == 1
    assert converted_ist.minute == 30

    # 3. Formatted IST string includes timezone
    formatted = format_ist(utc_night)
    assert "IST" in formatted
    assert "02 Aug 2026" in formatted

    # 4. Deadline evaluation under IST today
    yesterday_ist = today_ist() - timedelta(days=1)
    tomorrow_ist = today_ist() + timedelta(days=1)
    assert is_deadline_passed(yesterday_ist) is True
    assert is_deadline_passed(tomorrow_ist) is False


def test_age_table_context_parsing():
    """D2: Parse 'Between X years and Y years', extract cut-off date, and reject min >= max."""
    # 1. Pattern 'Between X years and Y years'
    text_between = "Candidate must be between 20 years and 28 years of age."
    age_min, age_max = _extract_age_range(text_between)
    assert age_min == 20
    assert age_max == 28

    # 2. Extract cut-off date from 'Age as on 01.08.2026'
    text_cutoff = "Eligibility Criteria: Age (as on 01.08.2026): 20 to 30 years."
    cutoff = _extract_age_cutoff_date(text_cutoff)
    assert cutoff == date(2026, 8, 1)

    # 3. Reject invalid range min >= max
    invalid_text = """
    Post: Assistant Manager
    Age limit: between 30 to 20 years.
    Degree: Graduation.
    """
    posts = extract_posts_fallback(invalid_text)
    assert len(posts) >= 1
    # Invalid age range is rejected to prevent corrupt criteria
    assert (
        posts[0].age_min is None or posts[0].age_max is None or posts[0].age_min < posts[0].age_max
    )
    assert posts[0].needs_review is True or posts[0].confidence == "low"


def test_qualification_acronym_context_check():
    """D3: Single-letter and short acronyms (B.E., M.E., B.A.) must not match ordinary English words like 'be', 'me'."""
    # 1. Ordinary English text containing 'be' must NOT match B.E./B.Tech
    text_ordinary_be = "Candidates should be Indian citizens and must be at least 18 years of age."
    deg_be = _extract_degree(text_ordinary_be)
    assert deg_be != "B.E./B.Tech"

    # 2. Ordinary English text containing 'me' must NOT match M.E./M.Tech
    text_ordinary_me = "All correspondence must be addressed to me directly."
    deg_me = _extract_degree(text_ordinary_me)
    assert deg_me != "M.E./M.Tech"

    # 3. Legitimate qualification mentions must match correctly
    text_valid_be = (
        "Educational Qualification: Degree in B.E. (Mechanical) from a recognized university."
    )
    assert _extract_degree(text_valid_be) == "B.E./B.Tech"

    text_valid_ba = "Minimum Qualification: Degree of B.A. or equivalent."
    assert _extract_degree(text_valid_ba) == "B.A."


def test_multi_post_per_notification_parsing():
    """D4: Multi-post parsing extracts all distinct post designations without arbitrary 5-post cap."""
    multi_post_text = """
    RECRUITMENT NOTIFICATION 2026
    1. Designation: Assistant Section Officer
    2. Designation: Junior Statistical Officer
    3. Designation: Tax Assistant
    4. Designation: Sub-Inspector
    5. Designation: Auditor
    6. Designation: Accountant
    7. Designation: Upper Division Clerk
    8. Designation: Senior Secretariat Assistant
    """
    posts = extract_posts_fallback(multi_post_text)
    # Must extract beyond the old cap of 5 posts
    assert len(posts) >= 7
    post_names = [p.post_name.lower() for p in posts]
    assert any("auditor" in name for name in post_names)
    assert any("accountant" in name for name in post_names)
    assert any("clerk" in name for name in post_names)


def test_exclude_reservation_percentages_from_marks(session: Session):
    """D5: Disability (e.g. 40% PwD) and reservation quota percentages must NOT be extracted as marks."""
    # Text with reservation quota percentages only
    reservation_text = """
    Reservation Policy:
    27% of vacancies are reserved for OBC candidates, 15% for SC, 10% for EWS,
    and 40% benchmark disability for PwD reservation.
    """
    pct = _extract_percentage(reservation_text)
    # Must NOT extract 27%, 15%, 10%, or 40% as qualifying marks
    assert pct is None

    # Text with both reservation and legitimate qualifying marks
    mixed_text = """
    Reservation: 40% disability for PwD and 27% quota for OBC.
    Educational Qualification: Candidate must possess Bachelor's Degree with minimum 60% marks in aggregate.
    """
    pct_valid = _extract_percentage(mixed_text)
    assert pct_valid == 60.0


def test_missing_deadline_caps_verdict_at_check(session: Session):
    """D6: When application deadline is missing or unparsed, verdict must be capped at Check (ADR-0001)."""
    engine = EligibilityEngine(session)

    # Notification with NO last_date (deadline unknown)
    notif = Notification(
        title="Govt Notification",
        url="https://ssc.gov.in/notice.pdf",
        last_date=None,  # Missing deadline
        age_cutoff_date=date(2026, 8, 1),
    )
    session.add(notif)
    session.flush()

    post = Post(
        notification_id=notif.id,
        post_name="Officer",
        age_max=30,
        required_degree="Bachelor's Degree",
    )
    session.add(post)
    session.flush()

    cand = Profile(
        dob=date(2000, 1, 1),
        category="General",
        degree="B.Tech",
        education_level="Graduation",
    )
    session.add(cand)
    session.flush()

    result = engine.check_post(cand, post)
    # Verdict must be capped at Check because deadline is unknown
    assert result.verdict == "check"
    assert "deadline is unknown" in (result.reasons or "").lower()


def test_A12_email_service_abstraction():
    """A12: Email service interface provides structured email dispatch with console/mock fallbacks."""
    from app.services.email import MockEmailService

    service = MockEmailService()
    success = service.send_otp_email(
        recipient="user@example.com",
        otp_code="123456",
        purpose="Email Verification",
    )
    assert success is True
    assert len(service.outbox) == 1
    assert service.outbox[0]["recipient"] == "user@example.com"
    assert "123456" in service.outbox[0]["body"]
