"""Unit tests for GovMatch Eligibility Engine."""

from datetime import date
import pytest
from sqlmodel import Session, create_engine, SQLModel

from app.engine.eligibility import EligibilityEngine, Verdict
from app.models.notification import Notification
from app.models.post import Post
from app.models.profile import Profile


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_age_calculation_boundary_and_cutoff(session: Session):
    engine = EligibilityEngine(session)

    # Cutoff date: 2024-08-01
    notif = Notification(
        title="Test Notification",
        url="https://example.com/notif",
        age_cutoff_date=date(2024, 8, 1),
    )
    session.add(notif)
    session.flush()

    post = Post(
        notification_id=notif.id,
        post_name="Sample Post",
        age_min=18,
        age_max=30,
    )
    session.add(post)
    session.flush()

    # Candidate A: Born 1994-08-01 -> Exactly 30 years old on 2024-08-01 -> Passes General (max 30)
    cand_a = Profile(
        dob=date(1994, 8, 1),
        category="General",
    )
    v_a = engine._check_age(cand_a, post)
    assert v_a.passed is True
    assert "within limit 30" in v_a.reason

    # Candidate B: Born 1993-08-01 -> 31 years old on 2024-08-01 -> Exceeds for General (max 30)
    cand_b = Profile(
        dob=date(1993, 8, 1),
        category="General",
    )
    v_b = engine._check_age(cand_b, post)
    assert v_b.passed is False
    assert "exceeds" in v_b.reason

    # Candidate C: Born 1993-08-01 -> Age 31 on 2024-08-01 -> OBC category (+3 yrs relaxation = 33) -> Passes OBC!
    cand_c = Profile(
        dob=date(1993, 8, 1),
        category="OBC",
    )
    v_c = engine._check_age(cand_c, post)
    assert v_c.passed is True
    assert "within limit 30 (+3 relaxation)" in v_c.reason

    # Candidate D: Below minimum age (Born 2007-08-02 -> 16 yrs old) -> Fails minimum
    cand_d = Profile(
        dob=date(2007, 8, 2),
        category="General",
    )
    v_d = engine._check_age(cand_d, post)
    assert v_d.passed is False
    assert "below minimum" in v_d.reason


def test_pwd_and_ex_serviceman_relaxation(session: Session):
    engine = EligibilityEngine(session)

    notif = Notification(
        title="Exam Notif",
        url="https://example.com",
        age_cutoff_date=date(2024, 1, 1),
    )
    session.add(notif)
    session.flush()

    post = Post(
        notification_id=notif.id,
        post_name="Officer",
        age_max=30,
    )
    session.add(post)
    session.flush()

    # Born 1986-01-01 -> Age 38 on 2024-01-01
    # SC + PwD = +15 relaxation per DoPT rules -> Max age 45 -> Passes!
    cand = Profile(
        dob=date(1986, 1, 1),
        category="SC",
        pwd=True,
    )
    v = engine._check_age(cand, post)
    assert v.passed is True
    assert "max 45" in v.reason


def test_education_degree_aliases(session: Session):
    engine = EligibilityEngine(session)
    post = Post(notification_id=1, post_name="P", required_degree="Bachelor's Degree")

    # B.Tech candidate matches Bachelor's Degree
    p_btech = Profile(dob=date(1998, 1, 1), degree="B.Tech")
    assert engine._check_education(p_btech, post).passed is True

    # B.Sc candidate matches Bachelor's Degree
    p_bsc = Profile(dob=date(1998, 1, 1), degree="B.Sc")
    assert engine._check_education(p_bsc, post).passed is True

    # 12th pass post matches candidate with higher graduation
    post_12th = Post(notification_id=1, post_name="Clerk", required_degree="12th Pass")
    assert engine._check_education(p_btech, post_12th).passed is True

    # Specialized post requires MCA
    post_mca = Post(notification_id=1, post_name="Specialist", required_degree="MCA")
    p_ba = Profile(dob=date(1998, 1, 1), degree="B.A.")
    assert engine._check_education(p_ba, post_mca).passed is False


def test_branch_match(session: Session):
    engine = EligibilityEngine(session)

    post_cs = Post(notification_id=1, post_name="IT", required_branch="Computer Science, Information Technology")
    p_cs = Profile(dob=date(1998, 1, 1), branch="Computer Science")
    p_mech = Profile(dob=date(1998, 1, 1), branch="Mechanical Engineering")

    assert engine._check_branch(p_cs, post_cs).passed is True
    assert engine._check_branch(p_mech, post_cs).passed is False

    post_any = Post(notification_id=1, post_name="General", required_branch="Any Discipline")
    assert engine._check_branch(p_mech, post_any).passed is True


def test_percentage_and_cgpa_conversion(session: Session):
    engine = EligibilityEngine(session)
    post = Post(notification_id=1, post_name="Analyst", min_percentage=60.0)

    # 70% meets 60%
    p1 = Profile(dob=date(1998, 1, 1), percentage=70.0)
    assert engine._check_percentage(p1, post).passed is True

    # 55% fails 60%
    p2 = Profile(dob=date(1998, 1, 1), percentage=55.0)
    assert engine._check_percentage(p2, post).passed is False

    # CGPA 7.0 without explicit percentage -> returns Check (audit fix: no auto-conversion)
    p3 = Profile(dob=date(1998, 1, 1), cgpa=7.0)
    assert engine._check_percentage(p3, post).passed is None  # Check, not auto-converted

    # Missing percentage and CGPA -> Check needed (None)
    p4 = Profile(dob=date(1998, 1, 1))
    assert engine._check_percentage(p4, post).passed is None


def test_state_restriction_accuracy(session: Session):
    engine = EligibilityEngine(session)

    post_all_india = Post(notification_id=1, post_name="SSC", state_restriction="All India")
    p_delhi = Profile(dob=date(1998, 1, 1), state="Delhi")
    assert engine._check_state(p_delhi, post_all_india).passed is True

    # Critical test: 'Tamil Nadu' must not false-positive match 'na' inside words
    post_tn = Post(notification_id=1, post_name="TNPSC", state_restriction="Tamil Nadu")
    assert engine._check_state(p_delhi, post_tn).passed is False

    p_tn = Profile(dob=date(1998, 1, 1), state="Tamil Nadu")
    assert engine._check_state(p_tn, post_tn).passed is True


def test_verdict_aggregation(session: Session):
    # All True -> Eligible
    v1 = [Verdict("age", True, "ok"), Verdict("degree", True, "ok")]
    verdict, _ = EligibilityEngine._aggregate(v1)
    assert verdict == "eligible"

    # Any False -> Not Eligible
    v2 = [Verdict("age", True, "ok"), Verdict("state", False, "state mismatch")]
    verdict, reasons = EligibilityEngine._aggregate(v2)
    assert verdict == "not_eligible"
    assert "state mismatch" in reasons[0]

    # No False, but has None -> Check
    v3 = [Verdict("age", True, "ok"), Verdict("edu", None, "needs manual review")]
    verdict, reasons = EligibilityEngine._aggregate(v3)
    assert verdict == "check"
    assert "needs manual review" in reasons[0]
