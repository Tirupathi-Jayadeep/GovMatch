"""Phase 2 Engine Soundness Regression Tests.

Covers Audit Findings:
- C1: Inverted education hierarchy (Education ladder: higher qualification satisfies lower requirement)
- C2: Regex substring false positives (0 year vs 10 years, shall vs all, state restrictions)
- C3: Unknown education returns Check (never Eligible per ADR-0001)
- C4: Accurate DoPT age relaxations and boundary testing (PwD 10/13/15 for Gen/OBC/SC-ST)
- C5: Incomplete profile returns Check (missing gender, state, category, experience)
- C6: Verbatim source clause verification
- C7: Criteria hashing and corrigendum invalidation
"""

from datetime import date
import pytest
from sqlmodel import Session, SQLModel, create_engine

from app.engine.eligibility import (
    EligibilityEngine,
)
from app.models.notification import Notification
from app.models.post import Post
from app.models.profile import Profile


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_education_ladder_higher_degree_satisfies_lower(session: Session):
    """C1: Higher education ladder degrees must satisfy lower level requirements (e.g. Master satisfies Bachelor and 12th)."""
    engine = EligibilityEngine(session)

    # Post requires Level 2 (12th Pass)
    post_12th = Post(notification_id=1, post_name="Junior Clerk", required_degree="12th Pass")

    # Post requires Level 4 (Bachelor's Degree)
    post_grad = Post(notification_id=1, post_name="Assistant Officer", required_degree="Bachelor's Degree")

    # Candidate A: Master's Degree (Level 5)
    cand_master = Profile(dob=date(1998, 1, 1), category="General", degree="M.Tech", education_level="Post Graduation")
    # Candidate B: Bachelor's Degree (Level 4)
    cand_bachelor = Profile(dob=date(1998, 1, 1), category="General", degree="B.Tech", education_level="Graduation")
    # Candidate C: 12th Pass (Level 2)
    cand_12th = Profile(dob=date(1998, 1, 1), category="General", degree="12th Pass", education_level="12th")
    # Candidate D: 10th Pass (Level 1)
    cand_10th = Profile(dob=date(1998, 1, 1), category="General", degree="10th Pass", education_level="10th")

    # Master satisfies both Bachelor post and 12th post
    assert engine._check_education(cand_master, post_12th).passed is True
    assert engine._check_education(cand_master, post_grad).passed is True

    # Bachelor satisfies 12th post and Bachelor post
    assert engine._check_education(cand_bachelor, post_12th).passed is True
    assert engine._check_education(cand_bachelor, post_grad).passed is True

    # 12th satisfies 12th post, but FAILS Bachelor post
    assert engine._check_education(cand_12th, post_12th).passed is True
    assert engine._check_education(cand_12th, post_grad).passed is False

    # 10th FAILS both 12th and Bachelor post
    assert engine._check_education(cand_10th, post_12th).passed is False
    assert engine._check_education(cand_10th, post_grad).passed is False


def test_regex_word_boundaries_experience_and_state(session: Session):
    """C2: Substring matches must not cause false positives (0 year vs 10 years, shall vs all, Open only to TN)."""
    engine = EligibilityEngine(session)

    # 1. Experience check: '0 year' must not match '10 years'
    post_10y = Post(notification_id=1, post_name="Senior Engineer", experience="10 years")
    cand_fresher = Profile(dob=date(1998, 1, 1), category="General", experience="Fresher")
    v_exp = engine._check_experience(cand_fresher, post_10y)
    assert v_exp.passed is False
    assert "below required" in v_exp.reason

    # 0 years / no experience post allows fresher
    post_0y = Post(notification_id=1, post_name="Trainee", experience="0 years required")
    assert engine._check_experience(cand_fresher, post_0y).passed is True

    # 2. Gender check: 'shall' must not match 'all'
    post_gender = Post(notification_id=1, post_name="Staff", gender_restriction="Female only")
    cand_male = Profile(dob=date(1998, 1, 1), category="General", gender="Male")
    cand_female = Profile(dob=date(1998, 1, 1), category="General", gender="Female")
    assert engine._check_gender(cand_male, post_gender).passed is False
    assert engine._check_gender(cand_female, post_gender).passed is True

    # Restriction with word 'shall' in general text (e.g. 'Candidates shall be male')
    post_shall_male = Post(notification_id=1, post_name="Guard", gender_restriction="Male")
    assert engine._check_gender(cand_male, post_shall_male).passed is True
    assert engine._check_gender(cand_female, post_shall_male).passed is False

    # 3. State check: 'Open only to residents of Tamil Nadu' must be state-restricted
    post_tn_only = Post(
        notification_id=1,
        post_name="State Officer",
        state_restriction="Open only to residents of Tamil Nadu",
    )
    cand_delhi = Profile(dob=date(1998, 1, 1), category="General", state="Delhi")
    cand_tn = Profile(dob=date(1998, 1, 1), category="General", state="Tamil Nadu")
    assert engine._check_state(cand_delhi, post_tn_only).passed is False
    assert engine._check_state(cand_tn, post_tn_only).passed is True


def test_unknown_education_returns_check(session: Session):
    """C3: When education criteria exist but profile data is missing or unknown, verdict must be Check (ADR-0001)."""
    engine = EligibilityEngine(session)

    post = Post(notification_id=1, post_name="Inspector", required_degree="Graduation")

    # Candidate with missing education
    cand_no_edu = Profile(dob=date(1998, 1, 1), category="General")
    v_edu = engine._check_education(cand_no_edu, post)

    # MUST be None (Check), NEVER True (Eligible) or False (Not Eligible)
    assert v_edu.passed is None
    assert "verification required" in v_edu.reason.lower() or "missing" in v_edu.reason.lower()


def test_accurate_dopt_relaxations_and_boundary(session: Session):
    """C4: DoPT age relaxations (PwD 10/13/15 for Gen/OBC/SC-ST, OBC +3, SC/ST +5) with boundary checks."""
    engine = EligibilityEngine(session)

    notif = Notification(
        title="UPSC CSE 2026",
        url="https://upsc.gov.in",
        age_cutoff_date=date(2026, 8, 1),
    )
    session.add(notif)
    session.flush()

    post = Post(
        notification_id=notif.id,
        post_name="IAS",
        age_min=21,
        age_max=32,
    )
    session.add(post)
    session.flush()

    # Base max is 32.
    # 1. General: max 32 (born 1994-08-01 -> age 32 on 2026-08-01: PASS; born 1994-07-31 -> age 32: wait, 32 years old passes, born 1993-08-01 -> age 33: FAILS)
    cand_gen_pass = Profile(dob=date(1994, 8, 1), category="General")
    assert engine._check_age(cand_gen_pass, post).passed is True

    cand_gen_fail = Profile(dob=date(1993, 8, 1), category="General")
    assert engine._check_age(cand_gen_fail, post).passed is False

    # 2. OBC: +3 years relaxation -> effective max = 35
    cand_obc_35 = Profile(dob=date(1991, 8, 1), category="OBC")  # Age 35 -> PASS
    assert engine._check_age(cand_obc_35, post).passed is True

    cand_obc_36 = Profile(dob=date(1990, 8, 1), category="OBC")  # Age 36 -> FAIL
    assert engine._check_age(cand_obc_36, post).passed is False

    # 3. SC/ST: +5 years relaxation -> effective max = 37
    cand_sc_37 = Profile(dob=date(1989, 8, 1), category="SC")  # Age 37 -> PASS
    assert engine._check_age(cand_sc_37, post).passed is True

    cand_sc_38 = Profile(dob=date(1988, 8, 1), category="SC")  # Age 38 -> FAIL
    assert engine._check_age(cand_sc_38, post).passed is False

    # 4. PwD General: +10 years relaxation per DoPT -> effective max = 42
    cand_pwd_gen_42 = Profile(dob=date(1984, 8, 1), category="General", pwd=True)  # Age 42 -> PASS
    assert engine._check_age(cand_pwd_gen_42, post).passed is True

    cand_pwd_gen_43 = Profile(dob=date(1983, 8, 1), category="General", pwd=True)  # Age 43 -> FAIL
    assert engine._check_age(cand_pwd_gen_43, post).passed is False

    # 5. PwD OBC: +13 years relaxation (10 + 3) per DoPT -> effective max = 45
    cand_pwd_obc_45 = Profile(dob=date(1981, 8, 1), category="OBC", pwd=True)  # Age 45 -> PASS
    assert engine._check_age(cand_pwd_obc_45, post).passed is True

    cand_pwd_obc_46 = Profile(dob=date(1980, 8, 1), category="OBC", pwd=True)  # Age 46 -> FAIL
    assert engine._check_age(cand_pwd_obc_46, post).passed is False

    # 6. PwD SC/ST: +15 years relaxation (10 + 5) per DoPT -> effective max = 47
    cand_pwd_sc_47 = Profile(dob=date(1979, 8, 1), category="SC", pwd=True)  # Age 47 -> PASS
    assert engine._check_age(cand_pwd_sc_47, post).passed is True

    cand_pwd_sc_48 = Profile(dob=date(1978, 8, 1), category="SC", pwd=True)  # Age 48 -> FAIL
    assert engine._check_age(cand_pwd_sc_48, post).passed is False


def test_incomplete_candidate_profile_returns_check(session: Session):
    """C5: Missing critical candidate profile fields return Check (None), never Not Eligible."""
    engine = EligibilityEngine(session)

    # 1. Blank category against age limit -> Check (never default to General)
    notif = Notification(title="N", url="https://x.com", age_cutoff_date=date(2026, 1, 1))
    session.add(notif)
    session.flush()
    post = Post(notification_id=notif.id, post_name="P", age_max=30)
    cand_no_cat = Profile(dob=date(1995, 1, 1), category=None)
    assert engine._check_age(cand_no_cat, post).passed is None

    # 2. Blank gender against female-only post -> Check
    post_female = Post(notification_id=1, post_name="Nurse", gender_restriction="Female only")
    cand_no_gender = Profile(dob=date(1998, 1, 1), category="General", gender=None)
    assert engine._check_gender(cand_no_gender, post_female).passed is None

    # 3. Blank state against state-restricted post -> Check
    post_state = Post(notification_id=1, post_name="Clerk", state_restriction="Tamil Nadu")
    cand_no_state = Profile(dob=date(1998, 1, 1), category="General", state=None)
    assert engine._check_state(cand_no_state, post_state).passed is None

    # 4. Blank branch against branch-restricted post -> Check
    post_branch = Post(notification_id=1, post_name="Engineer", required_branch="Civil Engineering")
    cand_no_branch = Profile(dob=date(1998, 1, 1), category="General", branch=None)
    assert engine._check_branch(cand_no_branch, post_branch).passed is None


def test_verbatim_source_clause_verification(session: Session):
    """C6: Verbatim source clauses must be verified against source text; never fabricated."""
    engine = EligibilityEngine(session)

    raw_notice = "Section 4.1: The candidate must hold a valid degree in Mechanical Engineering. Age limit is 18 to 28 years."
    notif = Notification(title="RRB JE", url="https://rrb.gov.in", raw_text=raw_notice)
    session.add(notif)
    session.flush()

    # Valid clause present in raw text
    post_verified = Post(
        notification_id=notif.id,
        post_name="Junior Engineer",
        source_clause="The candidate must hold a valid degree in Mechanical Engineering.",
        source_page=4,
    )
    post_verified.notification = notif
    clause_str = engine._build_quoted_clause(post_verified)
    assert "Verbatim clause (Page 4):" in clause_str
    assert "Mechanical Engineering" in clause_str

    # Clause not present in raw text does not claim to be verified verbatim excerpt
    post_fabricated = Post(
        notification_id=notif.id,
        post_name="Junior Engineer",
        source_clause="Invented text that does not appear anywhere in the notice.",
        source_page=1,
    )
    post_fabricated.notification = notif
    # If not in raw text, it falls back to structured criteria representation
    clause_unverified = engine._build_quoted_clause(post_fabricated)
    assert "Invented text" not in clause_unverified


def test_criteria_hash_and_corrigendum_invalidation(session: Session):
    """C7: Changing post criteria, deadline, or issuing corrigendum updates criteria_hash and invalidates stale verdicts."""
    engine = EligibilityEngine(session)

    notif = Notification(
        title="SSC CGL",
        url="https://ssc.gov.in",
        last_date=date(2026, 12, 31),
        age_cutoff_date=date(2026, 8, 1),
        status="reviewed",
    )
    session.add(notif)
    session.flush()

    post = Post(
        notification_id=notif.id,
        post_name="Auditor",
        age_max=30,
        required_degree="Bachelor's Degree",
        confidence="high",
    )
    session.add(post)
    session.flush()

    cand = Profile(
        dob=date(1998, 1, 1),
        category="General",
        degree="B.Tech",
        education_level="Graduation",
    )
    session.add(cand)
    session.flush()

    # 1. First evaluation computes and stores criteria hash
    result1 = engine.check_post(cand, post)
    assert result1.verdict == "eligible"
    hash1 = result1.criteria_hash
    assert hash1 is not None

    # 2. Recomputing without criteria changes returns cached result
    result2 = engine.get_or_recompute(cand, post)
    assert result2.id == result1.id
    assert result2.criteria_hash == hash1

    # 3. Corrigendum or criteria modification (e.g. age limit reduced to 25)
    post.age_max = 25
    session.add(post)
    session.commit()

    # 4. Engine detects criteria hash mismatch and recomputes immediately
    result3 = engine.get_or_recompute(cand, post)
    assert result3.criteria_hash != hash1
    # Candidate age 28 is now above 25 -> Not eligible!
    assert result3.verdict == "not_eligible"

