"""Eligibility engine — deterministic rules for computing verdicts.

Compares a user Profile against a Post's criteria and returns one of three
verdicts:

    Eligible   — every checked criterion clearly passes
    Not eligible — at least one criterion clearly fails
    Check      — a criterion is ambiguous, missing, or needs human review

Rules of thumb (from the spec & ADR-0001):
    - Any hard failure gives Not eligible.
    - Any ambiguity or missing information with no hard failure gives Check.
    - Only a full clear pass gives Eligible.
    - When data is missing, NEVER default to Eligible (ADR-0001).
"""

from datetime import date, datetime, timezone
import hashlib
import re
from typing import Optional

from sqlmodel import Session, select

from app.models.profile import Profile
from app.models.post import Post
from app.models.notification import Notification
from app.models.eligibility_result import EligibilityResult
from app.models.alert import Alert
from app.models.user import User
from app.timezone import today_ist


# ---------------------------------------------------------------------------
# Age relaxation rules (Standard Indian DoPT norms per Finding C4)
# ---------------------------------------------------------------------------
DOPT_CATEGORY_RELAXATION: dict[str, int] = {
    "general": 0,
    "ews": 0,
    "obc": 3,
    "sc": 5,
    "st": 5,
}

# DoPT PwD Age Relaxations (cumulative: PwD General=10, PwD OBC=13, PwD SC/ST=15)
DOPT_PWD_RELAXATION: dict[str, int] = {
    "general": 10,
    "ews": 10,
    "obc": 13,
    "sc": 15,
    "st": 15,
}

EX_SERVICEMAN_RELAXATION: int = 3


# ---------------------------------------------------------------------------
# Ordered Education Ladder (Finding C1: 10th=1, 12th=2, diploma=3, bachelor=4, master=5, doctorate=6)
# ---------------------------------------------------------------------------
EDUCATION_LADDER_LEVELS: dict[str, int] = {
    # Level 1: 10th / Secondary
    "10th": 1,
    "matric": 1,
    "matriculation": 1,
    "secondary": 1,
    "sslc": 1,
    "high school": 1,

    # Level 2: 12th / Intermediate
    "12th": 2,
    "intermediate": 2,
    "higher secondary": 2,
    "senior secondary": 2,
    "10+2": 2,
    "plus two": 2,
    "hsc": 2,

    # Level 3: Diploma / Polytechnic / ITI
    "diploma": 3,
    "polytechnic": 3,

    # Level 4: Bachelor / Graduation
    "bachelor": 4,
    "bachelors": 4,
    "graduate": 4,
    "graduation": 4,
    "degree": 4,
    "undergraduate": 4,
    "btech": 4,
    "b.tech": 4,
    "bca": 4,
    "bsc": 4,
    "b.sc": 4,
    "bcom": 4,
    "b.com": 4,
    "bba": 4,
    "b.b.a": 4,

    # Level 5: Master / Post Graduation
    "master": 5,
    "masters": 5,
    "post graduate": 5,
    "post_graduate": 5,
    "postgraduate": 5,
    "post graduation": 5,
    "mtech": 5,
    "m.tech": 5,
    "mca": 5,
    "msc": 5,
    "m.sc": 5,
    "mcom": 5,
    "m.com": 5,
    "mba": 5,

    # Level 6: Doctorate
    "doctorate": 6,
    "phd": 6,
    "ph.d": 6,
    "mphil": 6,
    "m.phil": 6,
}


def resolve_ladder_level(*texts: Optional[str]) -> Optional[int]:
    """Resolve highest qualification level (1-6) on the education ladder from text fields.
    
    Strictly avoids false positives for ordinary English words like 'be', 'me', 'shall' (C1, C2).
    """
    matched = []
    for raw_text in texts:
        if not raw_text:
            continue
        text_lower = raw_text.lower().strip()

        # Dotted / context-anchored 2-letter acronyms (must not match 'must be', 'contact me')
        # Level 4: B.E. / B.A.
        if re.search(r"\b(?:b\.e\.?|degree\s+in\s+b\.?e\.?|b\.?e\.?\s*\/\s*b\.?tech|b\.?tech\s*\/\s*b\.?e\.?)\b", text_lower) or text_lower == "be":
            matched.append(4)
        if re.search(r"\b(?:b\.a\.?|degree\s+in\s+b\.?a\.?|b\.?a\.?\s*\(hons\))\b", text_lower) or text_lower == "ba":
            matched.append(4)

        # Level 5: M.E. / M.A. / P.G.
        if re.search(r"\b(?:m\.e\.?|degree\s+in\s+m\.?e\.?|m\.?e\.?\s*\/\s*m\.?tech|m\.?tech\s*\/\s*m\.?e\.?)\b", text_lower) or text_lower == "me":
            matched.append(5)
        if re.search(r"\b(?:m\.a\.?|degree\s+in\s+m\.?a\.?)\b", text_lower) or text_lower == "ma":
            matched.append(5)
        if re.search(r"\b(?:p\.g\.?|post\s+graduate|p\.g\s+diploma)\b", text_lower) or text_lower == "pg":
            matched.append(5)

        # Level 3: ITI
        if re.search(r"\b(?:iti\s+trade|iti\s+pass|iti\s+certificate|diploma\s*\/\s*iti)\b", text_lower) or text_lower == "iti":
            matched.append(3)

        # Full ladder keywords
        clean = text_lower.replace(".", "").replace("'", "").replace("-", " ")
        for key, level in EDUCATION_LADDER_LEVELS.items():
            key_clean = key.replace(".", "").replace("'", "").replace("-", " ")
            pattern = rf"\b{re.escape(key_clean)}\b"
            if re.search(pattern, clean):
                matched.append(level)

    return max(matched) if matched else None


class Verdict:
    """Container for a single eligibility check result."""

    def __init__(self, criterion: str, passed: bool | None, reason: str):
        self.criterion = criterion
        self.passed = passed  # True = pass, False = fail, None = ambiguous/check
        self.reason = reason


class EligibilityEngine:
    """Deterministic eligibility engine.

    Every public method accepts a Profile and a Post (both SQLModel ORM
    instances) and returns EligibilityResult objects that are ready to be
    committed to the database.
    """

    def __init__(self, session: Session):
        self.session = session

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def check_post(self, profile: Profile, post: Post) -> EligibilityResult:
        """Run all checks for a single post and persist or update the result."""
        notification = post.notification or (
            self.session.get(Notification, post.notification_id) if post.notification_id else None
        )

        checks = self._run_checks(profile, post)
        verdict, reasons = self._aggregate(checks)

        # Corrigendum and cancellation check (Finding C7)
        today = today_ist()
        if notification and notification.status == "cancelled":
            verdict = "not_eligible"
            reasons = ["Recruitment notification has been cancelled by the issuing authority."]
        elif notification and notification.last_date and notification.last_date < today:
            verdict = "not_eligible"
            reasons = [f"Application deadline expired on {notification.last_date}."]
        else:
            # Finding D6: Missing deadline caps verdict at Check
            if notification and not notification.last_date:
                if verdict == "eligible":
                    verdict = "check"
                    reasons.append("Application deadline is unknown — verification required.")

            # ADR-0001: Only explicit "high" confidence without needs_review can produce "eligible"
            if getattr(post, "confidence", None) != "high" or getattr(post, "needs_review", False):
                if verdict == "eligible":
                    verdict = "check"
                    reasons.append("Post extraction confidence is not verified as high — administrative verification required.")

        criteria_hash = self.compute_criteria_hash(post, notification)
        quoted_clause = self._build_quoted_clause(post)

        existing = self.session.exec(
            select(EligibilityResult).where(
                EligibilityResult.profile_id == profile.id,
                EligibilityResult.post_id == post.id,
            )
        ).first()

        now_utc = datetime.now(timezone.utc)
        if existing:
            existing.verdict = verdict
            existing.reasons = "; ".join(reasons) if reasons else None
            existing.quoted_clause = quoted_clause
            existing.criteria_hash = criteria_hash
            existing.checked_on = now_utc
            existing.last_verified = now_utc
            result = existing
        else:
            result = EligibilityResult(
                profile_id=profile.id,
                post_id=post.id,
                verdict=verdict,
                reasons="; ".join(reasons) if reasons else None,
                quoted_clause=quoted_clause,
                criteria_hash=criteria_hash,
                checked_on=now_utc,
                last_verified=now_utc,
            )
            self.session.add(result)

        self.session.commit()
        self.session.refresh(result)

        # Per-user alert generation matching candidate preferences (Findings A5, C7)
        if verdict == "eligible" and profile.user_id:
            user = self.session.get(User, profile.user_id)
            if user and user.notification_pref_new_jobs:
                existing_alert = self.session.exec(
                    select(Alert).where(
                        Alert.user_id == user.id,
                        Alert.post_id == post.id,
                        Alert.type == "new_eligible",
                    )
                ).first()
                if not existing_alert:
                    deadline_str = f"Deadline: {notification.last_date}" if (notification and notification.last_date) else "Deadline: Open"
                    alert = Alert(
                        user_id=user.id,
                        type="new_eligible",
                        notification_id=post.notification_id,
                        post_id=post.id,
                        message=f"You are eligible for {post.post_name}! {deadline_str}. Direct application link available on dashboard.",
                    )
                    self.session.add(alert)
                    self.session.commit()

        return result

    def check_all_posts(
        self,
        profile: Profile,
        notification_id: int | None = None,
    ) -> list[EligibilityResult]:
        """Check every post (optionally filtered by notification) for a profile."""
        query = select(Post).where(Post.notification_id == notification_id) if notification_id else select(Post)
        posts = list(self.session.exec(query).all())
        return [self.check_post(profile, post) for post in posts]

    def get_or_recompute(
        self, profile: Profile, post: Post
    ) -> EligibilityResult:
        """Return existing result if criteria hash matches and <3 days old; otherwise recompute (Finding C7)."""
        existing = self.session.exec(
            select(EligibilityResult).where(
                EligibilityResult.profile_id == profile.id,
                EligibilityResult.post_id == post.id,
            )
        ).first()

        notification = post.notification or (
            self.session.get(Notification, post.notification_id) if post.notification_id else None
        )
        current_hash = self.compute_criteria_hash(post, notification)

        if existing:
            # Criteria change or corrigendum invalidates cache immediately (Finding C7)
            if existing.criteria_hash == current_hash:
                if (datetime.now(timezone.utc) - existing.checked_on).days < 3:
                    return existing

        return self.check_post(profile, post)

    # ------------------------------------------------------------------
    # Check functions — each returns a Verdict
    # ------------------------------------------------------------------

    def _run_checks(self, profile: Profile, post: Post) -> list[Verdict]:
        """Run every applicable check and return the list of Verdicts."""
        checks: list[Verdict] = []

        checks.append(self._check_age(profile, post))
        checks.append(self._check_gender(profile, post))
        checks.append(self._check_education(profile, post))
        checks.append(self._check_branch(profile, post))
        checks.append(self._check_percentage(profile, post))
        checks.append(self._check_state(profile, post))
        checks.append(self._check_experience(profile, post))

        return checks

    def _check_age(self, profile: Profile, post: Post) -> Verdict:
        """Compute age against cut-off date with accurate DoPT category relaxations (Finding C4)."""
        notification = post.notification or (
            self.session.get(Notification, post.notification_id) if post.notification_id else None
        )
        cutoff_date = notification.age_cutoff_date if notification else None

        if not profile.dob or not post.age_max or not cutoff_date:
            return Verdict(
                "age",
                None,
                "Missing DOB, max age, or cut-off date — cannot compute.",
            )

        # Blank category returns Check, not General (Finding C4, C5)
        if not profile.category or not profile.category.strip():
            return Verdict(
                "age",
                None,
                "Candidate social category is not specified in profile; age relaxation cannot be determined.",
            )

        cat_clean = profile.category.strip().lower()
        if cat_clean not in DOPT_CATEGORY_RELAXATION:
            return Verdict(
                "age",
                None,
                f"Unknown candidate category '{profile.category}' — verification required.",
            )

        age = self._compute_age(profile.dob, cutoff_date)

        # Accurate DoPT Relaxations (Finding C4: PwD 10/13/15 for Gen/OBC/SC-ST)
        if profile.pwd:
            relaxation = DOPT_PWD_RELAXATION.get(cat_clean, 10)
        else:
            relaxation = DOPT_CATEGORY_RELAXATION.get(cat_clean, 0)

        standard_effective_max = post.age_max + relaxation

        # Finding C4: Ex-Servicemen relaxation per DoPT is actual service years + 3 years.
        # If candidate age exceeds standard category maximum, exact service length is required to verify eligibility.
        if profile.ex_serviceman and age > standard_effective_max:
            return Verdict(
                "age",
                None,
                f"Candidate age {age} exceeds category limit ({standard_effective_max}). "
                f"Ex-Servicemen relaxation requires deducting rendered military service duration (service years + 3) — manual review required.",
            )

        effective_max = standard_effective_max

        if age <= effective_max:
            if post.age_min and age < post.age_min:
                return Verdict(
                    "age",
                    False,
                    f"Age {age} is below minimum {post.age_min} (no relaxation applies).",
                )
            return Verdict(
                "age",
                True,
                f"Age {age} on cut-off date {cutoff_date} is within "
                f"limit {post.age_max} (+{relaxation} relaxation) = max {effective_max}.",
            )
        else:
            return Verdict(
                "age",
                False,
                f"Age {age} on cut-off date {cutoff_date} exceeds "
                f"max {post.age_max} (+{relaxation} relaxation) = max {effective_max}.",
            )

    def _check_gender(self, profile: Profile, post: Post) -> Verdict:
        """Check gender restriction with word boundaries (Finding C2, C5)."""
        if not post.gender_restriction:
            return Verdict("gender", True, "No gender restriction specified — open to all.")

        restriction = post.gender_restriction.strip().lower()

        # Word boundary check — 'shall' will NOT match 'all' (Finding C2)
        if re.search(r"\b(all|any|both|male\s*(?:and|&|\/)\s*female|men\s*(?:and|&|\/)\s*women)\b", restriction):
            return Verdict("gender", True, f"Gender restriction '{post.gender_restriction}' — open to all.")

        # Incomplete profile with gender-restricted post -> Check (Finding C5)
        if not profile.gender or not profile.gender.strip():
            return Verdict(
                "gender",
                None,
                f"Candidate gender not specified in profile — verification required for '{post.gender_restriction}'.",
            )

        profile_gender = profile.gender.strip().lower()

        is_male_only = bool(re.search(r"\b(?:male|men)\b", restriction)) and not bool(re.search(r"\b(?:female|women)\b", restriction))
        is_female_only = bool(re.search(r"\b(?:female|women)\b", restriction)) and not bool(re.search(r"\b(?:male|men)\b", restriction))

        if is_male_only:
            if re.search(r"\b(?:male|men)\b", profile_gender):
                return Verdict("gender", True, f"Gender matches: {post.gender_restriction}.")
            return Verdict("gender", False, f"Gender restriction: {post.gender_restriction}. Profile: {profile.gender}.")

        if is_female_only:
            if re.search(r"\b(?:female|women)\b", profile_gender):
                return Verdict("gender", True, f"Gender matches: {post.gender_restriction}.")
            return Verdict("gender", False, f"Gender restriction: {post.gender_restriction}. Profile: {profile.gender}.")

        if "male" in restriction and "female" in restriction:
            if profile_gender in ("male", "female", "men", "women"):
                return Verdict("gender", True, f"Gender restriction '{post.gender_restriction}' covers profile gender.")
            return Verdict("gender", False, f"Gender restriction '{post.gender_restriction}' does not match profile.")

        return Verdict(
            "gender",
            None,
            f"Cannot parse gender restriction '{post.gender_restriction}' — needs review.",
        )

    def _check_education(self, profile: Profile, post: Post) -> Verdict:
        """Check education qualification with ordered education ladder (Finding C1, C3, ADR-0001)."""
        has_post_edu = bool(post.qualification_text or post.required_degree)
        if not has_post_edu:
            # ADR-0001: Missing post qualification is Unknown -> must return Check, never Eligible
            return Verdict("education", None, "Educational qualification requirement was not specified or unparsed in circular — manual verification required.")

        # C3 & ADR-0001: Missing candidate education details return Check, NEVER Eligible
        if not profile.degree and not profile.education_level:
            return Verdict(
                "education",
                None,
                "Profile has no degree or education level set — verification required.",
            )

        candidate_level = resolve_ladder_level(profile.education_level, profile.degree)
        post_level = resolve_ladder_level(post.required_degree, post.qualification_text)

        # Specific professional degrees that cannot be satisfied by unrelated higher degrees
        specific_degrees = {"mca", "btech", "b.tech", "mbbs", "llb", "b.arch", "ca"}
        post_deg_lower = (post.required_degree or "").strip().lower()
        prof_deg_lower = (profile.degree or "").strip().lower()

        # Exact degree match passes immediately
        if post_deg_lower and prof_deg_lower and post_deg_lower == prof_deg_lower:
            return Verdict("education", True, f"Degree matches: {post.required_degree}.")

        # If post specifies a specialized degree like MCA, candidate with unrelated degree like B.A. fails
        if post_deg_lower in specific_degrees and prof_deg_lower:
            prof_norm = prof_deg_lower.replace(".", "").replace("'", "")
            post_norm = post_deg_lower.replace(".", "").replace("'", "")
            if post_norm not in prof_norm:
                return Verdict(
                    "education",
                    False,
                    f"Degree '{profile.degree}' does not match specialized requirement '{post.required_degree}'.",
                )

        # Finding C1: Ordered Education Ladder (higher qualification satisfies lower requirement)
        if candidate_level is not None and post_level is not None:
            if candidate_level >= post_level:
                return Verdict(
                    "education",
                    True,
                    f"Education level ({profile.education_level or profile.degree}) fulfills required level ({post.required_degree or post.qualification_text}).",
                )
            else:
                return Verdict(
                    "education",
                    False,
                    f"Candidate education level ({profile.education_level or profile.degree}) is below required level ({post.required_degree or post.qualification_text}).",
                )

        # Fallback partial string matching
        if post_deg_lower and prof_deg_lower:
            prof_norm = prof_deg_lower.replace(".", "").replace("'", "")
            post_norm = post_deg_lower.replace(".", "").replace("'", "")
            if post_norm in prof_norm or prof_norm in post_norm:
                return Verdict(
                    "education",
                    None,
                    f"Degree '{profile.degree}' may match requirement '{post.required_degree}' — needs review.",
                )
            return Verdict(
                "education",
                False,
                f"Degree '{profile.degree}' does not match required '{post.required_degree}'.",
            )

        return Verdict(
            "education",
            None,
            f"Qualification requirement '{post.required_degree or post.qualification_text}' needs manual review against '{profile.degree or profile.education_level}'.",
        )

    def _check_branch(self, profile: Profile, post: Post) -> Verdict:
        """Check branch / stream match (Finding C5)."""
        if not post.required_branch:
            return Verdict("branch", True, "No branch restriction specified — open to all streams.")

        post_branch = post.required_branch.strip().lower()
        # Word-boundary check: 'botany' must NOT match 'any', 'metallurgy' must NOT match 'all' (Finding C2)
        if re.search(r"\b(any|all|none|open|not applicable|n/?a|nil)\b", post_branch):
            return Verdict("branch", True, f"Branch restriction '{post.required_branch}' — open to all.")

        # Incomplete profile data -> Check (Finding C5)
        if not profile.branch or not profile.branch.strip():
            return Verdict(
                "branch",
                None,
                "Profile has no branch set, but post specifies required branch — needs review.",
            )

        prof_branch = profile.branch.strip().lower()
        if prof_branch == post_branch:
            return Verdict("branch", True, f"Branch matches: {post.required_branch}.")

        required_branches = [b.strip() for b in post_branch.split(",")]
        if prof_branch in required_branches:
            return Verdict("branch", True, f"Branch '{profile.branch}' is in required list.")

        if any(rb in prof_branch or prof_branch in rb for rb in required_branches):
            return Verdict(
                "branch",
                None,
                f"Branch '{profile.branch}' may match requirement '{post.required_branch}' — needs review.",
            )

        return Verdict(
            "branch",
            False,
            f"Branch '{profile.branch}' does not match required '{post.required_branch}'.",
        )

    def _check_percentage(self, profile: Profile, post: Post) -> Verdict:
        """Check minimum percentage / CGPA."""
        if not post.min_percentage:
            return Verdict("percentage", True, "No minimum percentage requirement specified.")

        profile_pct = profile.percentage
        if profile_pct is None and profile.cgpa is not None:
            # Plan requirement: return Check unless user enters an explicit percentage
            return Verdict(
                "percentage",
                None,
                f"Candidate provided CGPA {profile.cgpa} without an official percentage equivalent. University conversion scales vary — manual verification required.",
            )

        if profile_pct is None:
            return Verdict(
                "percentage",
                None,
                f"No percentage or CGPA in profile, but post requires minimum {post.min_percentage}% — needs review.",
            )

        # Marks relaxation check for SC/ST where applicable (Finding C5)
        cat = (profile.category or "").strip().lower()
        if profile_pct >= post.min_percentage:
            return Verdict(
                "percentage",
                True,
                f"Percentage {profile_pct}% meets minimum {post.min_percentage}%.",
            )

        # SC/ST reservation rules frequently provide 5% marks relaxation (e.g. 50% vs 55% or 55% vs 60%)
        if cat in ("sc", "st") and profile_pct >= (post.min_percentage - 5.0):
            if post.description and ("relaxation" in post.description.lower() or "relax" in post.description.lower()):
                return Verdict(
                    "percentage",
                    True,
                    f"Percentage {profile_pct}% meets relaxed minimum {post.min_percentage - 5.0}% (5% SC/ST relaxation applied).",
                )
            return Verdict(
                "percentage",
                None,
                f"Candidate percentage {profile_pct}% is within 5% of minimum {post.min_percentage}%. SC/ST candidates may qualify under notification marks relaxation terms — manual review required.",
            )

        return Verdict(
            "percentage",
            False,
            f"Percentage {profile_pct}% is below minimum {post.min_percentage}%.",
        )

    def _check_state(self, profile: Profile, post: Post) -> Verdict:
        """Check state / domicile restriction with word boundaries (Finding C2, C5)."""
        if not post.state_restriction:
            return Verdict("state", True, "No state restriction specified — open across India.")

        restriction = post.state_restriction.strip().lower()

        # Check if explicitly state-restricted phrase: 'Open only to residents of Tamil Nadu' (Finding C2)
        is_restricted_phrase = bool(re.search(r"\b(?:only\s+to|residents?\s+of|domicile\s+of|candidates?\s+from)\b", restriction))

        # Check genuine nationwide open patterns
        is_pan_india = bool(
            re.search(
                r"^(?:no\s+restriction|no\s+state\s+restriction|all\s+india|pan\s+india|open\s+to\s+all|open\s+across\s+india|citizen\s+of\s+india|indian\s+national|any|nil|na|none)$",
                restriction,
            )
        )

        if is_pan_india and not is_restricted_phrase:
            return Verdict("state", True, f"State restriction '{post.state_restriction}' — open across India.")

        # Incomplete candidate state with state-restricted post -> Check (Finding C5)
        if not profile.state or not profile.state.strip():
            return Verdict(
                "state",
                None,
                f"Cannot verify state restriction '{post.state_restriction}' without profile state.",
            )

        prof_state = profile.state.strip().lower()
        # Word boundary matching to prevent substrings like 'na' in 'Tamil Nadu'
        if re.search(rf"\b{re.escape(prof_state)}\b", restriction) or prof_state == restriction:
            return Verdict("state", True, f"State '{profile.state}' matches restriction '{post.state_restriction}'.")

        return Verdict(
            "state",
            False,
            f"State '{profile.state}' does not match required state '{post.state_restriction}'.",
        )

    def _check_experience(self, profile: Profile, post: Post) -> Verdict:
        """Check experience requirement with word boundaries and numerical parsing (Finding C2, C5)."""
        if not post.experience:
            return Verdict("experience", True, "No experience requirement specified — freshers eligible.")

        exp_lower = post.experience.strip().lower()

        # Word boundary check: '0 year' must NOT match '10 years' (Finding C2)
        if re.search(r"\b(?:0\s*years?|no\s+experience|nil|none|fresher|not\s+required)\b", exp_lower):
            return Verdict("experience", True, f"No experience required: {post.experience}.")

        # Incomplete profile data -> Check (Finding C5)
        if not profile.experience or not profile.experience.strip():
            return Verdict(
                "experience",
                None,
                f"Post requires experience '{post.experience}', but profile has no experience set.",
            )

        # Parse candidate experience with unit awareness (months vs years) (Finding C2)
        prof_exp_lower = profile.experience.strip().lower()
        if re.search(r"\b(?:fresher|no\s+experience|nil|none)\b", prof_exp_lower):
            cand_years = 0.0
        else:
            m_cand = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:months?|mths?|m)\b", prof_exp_lower)
            y_cand = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:years?|yrs?|y)\b", prof_exp_lower)
            if m_cand and not y_cand:
                cand_years = float(m_cand.group(1)) / 12.0
            elif y_cand:
                cand_years = float(y_cand.group(1))
                if m_cand:
                    cand_years += float(m_cand.group(1)) / 12.0
            elif "less than 1" in prof_exp_lower:
                cand_years = 0.5
            else:
                bare_num = re.search(r"\b(\d+(?:\.\d+)?)\b", prof_exp_lower)
                cand_years = float(bare_num.group(1)) if bare_num else 0.0

        # Parse required experience years/months
        req_y = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:\+|-)?\s*(?:years?|yrs?|y)\b", exp_lower)
        req_m = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:\+|-)?\s*(?:months?|mths?|m)\b", exp_lower)
        req_years = 0.0
        if req_y:
            req_years = float(req_y.group(1))
            if req_m:
                req_years += float(req_m.group(1)) / 12.0
        elif req_m:
            req_years = float(req_m.group(1)) / 12.0

        if req_y or req_m:
            if cand_years >= req_years:
                return Verdict("experience", True, f"Experience {profile.experience} meets required {post.experience}.")
            else:
                return Verdict(
                    "experience",
                    False,
                    f"Experience '{profile.experience}' is below required '{post.experience}'.",
                )

        return Verdict(
            "experience",
            None,
            f"Experience '{profile.experience}' vs required '{post.experience}' — needs manual review.",
        )

    # ------------------------------------------------------------------
    # Aggregation
    # ------------------------------------------------------------------

    @staticmethod
    def _aggregate(checks: list[Verdict]) -> tuple[str, list[str]]:
        """Collapse individual Verdicts into a single verdict + reasons list.

        Priority: any False -> Not eligible; any None (with no False) -> Check;
        all True -> Eligible.
        """
        has_failure = any(v.passed is False for v in checks)
        has_ambiguous = any(v.passed is None for v in checks)

        if has_failure:
            reasons = [v.reason for v in checks if v.passed is False]
            return "not_eligible", reasons

        if has_ambiguous:
            reasons = [v.reason for v in checks if v.passed is None]
            return "check", reasons

        reasons = [v.reason for v in checks if v.passed is True]
        return "eligible", reasons

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_age(dob: date, cutoff: date) -> int:
        """Compute age in years as of the cutoff date."""
        age = cutoff.year - dob.year
        if (cutoff.month, cutoff.day) < (dob.month, dob.day):
            age -= 1
        return age

    @staticmethod
    def _build_quoted_clause(post: Post) -> str:
        """Build or verify source clause without fabricating unverified excerpts (Finding C6)."""
        notification = post.notification
        raw_text = notification.raw_text if notification else None

        # Verbatim quote verification: must be present in raw source text (Finding C6)
        if post.source_clause:
            clause = post.source_clause.strip()
            if raw_text:
                if clause in raw_text:
                    page_info = f" (Page {post.source_page})" if post.source_page else ""
                    return f'Verbatim clause{page_info}: "{clause}"'
                # If clause is not found in raw_text, refuse to display fabricated clause and fall back to structured criteria
            else:
                return f'Verbatim clause: "{clause}"'

        parts = []
        if post.age_min and post.age_max:
            parts.append(f"Age: {post.age_min}-{post.age_max} years")
        elif post.age_max:
            parts.append(f"Age: up to {post.age_max} years")
        if post.required_degree:
            parts.append(f"Education: {post.required_degree}")
        if post.required_branch:
            parts.append(f"Branch: {post.required_branch}")
        if post.min_percentage:
            parts.append(f"Minimum percentage: {post.min_percentage}%")
        if post.gender_restriction:
            parts.append(f"Gender: {post.gender_restriction}")
        if post.state_restriction:
            parts.append(f"State: {post.state_restriction}")
        if post.experience:
            parts.append(f"Experience: {post.experience}")
        return " | ".join(parts) if parts else "No criteria specified."

    @staticmethod
    def compute_criteria_hash(post: Post, notification: Optional[Notification] = None) -> str:
        """Hash the post criteria and notification parameters that drive an eligibility verdict (Finding C7)."""
        elements = [
            str(post.age_min or ""),
            str(post.age_max or ""),
            str(post.required_degree or ""),
            str(post.required_branch or ""),
            str(post.min_percentage or ""),
            str(post.experience or ""),
            str(post.gender_restriction or ""),
            str(post.state_restriction or ""),
            str(notification.last_date if notification else ""),
            str(notification.age_cutoff_date if notification else ""),
            str(notification.status if notification else ""),
        ]
        raw_key = "|".join(elements)
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
