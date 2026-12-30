"""Framework-independent GovMatch rules. Legacy differences are audited in parity.py."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, time
from typing import Optional


@dataclass(frozen=True)
class ProfileInput:
    dob: date | None = None
    category: str | None = None
    pwd: bool = False
    ex_serviceman: bool = False
    gender: str | None = None
    education_level: str | None = None
    degree: str | None = None
    branch: str | None = None
    percentage: float | None = None
    cgpa: float | None = None
    state: str | None = None
    experience: str | None = None
    work_history: list = field(default_factory=list)
    indian_citizen: bool = False
    law_degree_date: date | None = None
    law_masters_date: date | None = None
    documented_legal_service: bool = False


@dataclass(frozen=True)
class NotificationInput:
    age_cutoff_date: date | None = None
    last_date: date | None = None
    status: str = "new"
    raw_text: str | None = None
    closing_time: time | None = None
    url: str = ""
    title: str = ""
    ingested_by: str = "manual"


@dataclass(frozen=True)
class PostInput:
    notification: NotificationInput | None = None
    age_min: int | None = None
    age_max: int | None = None
    qualification_text: str | None = None
    required_degree: str | None = None
    required_branch: str | None = None
    min_percentage: float | None = None
    description: str | None = None
    gender_restriction: str | None = None
    state_restriction: str | None = None
    experience: str | None = None
    confidence: str | None = None
    needs_review: bool = False
    source_clause: str | None = None
    source_page: int | None = None
    pathways: dict = field(default_factory=dict)
    post_name: str = ""
    requirement_states: dict = field(default_factory=dict)


OPTIONAL_REQUIREMENTS = (
    "gender_restriction", "required_branch", "min_percentage", "state_restriction", "experience",
)


def unresolved(post, name):
    value = getattr(post, name)
    present = bool(value.strip() if isinstance(value, str) else value)
    states = post.requirement_states
    if not isinstance(states, dict):
        return True
    if name not in states and not (post.notification and post.notification.ingested_by == "scraper"):
        return False
    state = states.get(name, "REQUIRED" if present else "UNKNOWN")
    return state != "REQUIRED" if present else state not in ("NO_RESTRICTION", "NOT_APPLICABLE")


# Annotation aliases retain the copied rule method signatures.
Profile = ProfileInput
Post = PostInput
Notification = NotificationInput

KNOWN_CATEGORIES = {"general", "ews", "obc", "sc", "st"}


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
        if (
            re.search(
                r"\b(?:b\.e\.?|degree\s+in\s+b\.?e\.?|b\.?e\.?\s*\/\s*b\.?tech|b\.?tech\s*\/\s*b\.?e\.?)\b",
                text_lower,
            )
            or text_lower == "be"
        ):
            matched.append(4)
        if (
            re.search(r"\b(?:b\.a\.?|degree\s+in\s+b\.?a\.?|b\.?a\.?\s*\(hons\))\b", text_lower)
            or text_lower == "ba"
        ):
            matched.append(4)

        # Level 5: M.E. / M.A. / P.G.
        if (
            re.search(
                r"\b(?:m\.e\.?|degree\s+in\s+m\.?e\.?|m\.?e\.?\s*\/\s*m\.?tech|m\.?tech\s*\/\s*m\.?e\.?)\b",
                text_lower,
            )
            or text_lower == "me"
        ):
            matched.append(5)
        if re.search(r"\b(?:m\.a\.?|degree\s+in\s+m\.?a\.?)\b", text_lower) or text_lower == "ma":
            matched.append(5)
        if (
            re.search(r"\b(?:p\.g\.?|post\s+graduate|p\.g\s+diploma)\b", text_lower)
            or text_lower == "pg"
        ):
            matched.append(5)

        # Level 3: ITI
        if (
            re.search(
                r"\b(?:iti\s+trade|iti\s+pass|iti\s+certificate|diploma\s*\/\s*iti)\b", text_lower
            )
            or text_lower == "iti"
        ):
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

    service_met: bool | None = None

    def __init__(self, criterion: str, passed: bool | None, reason: str, *, service_met=None):
        self.criterion = criterion
        self.passed = passed  # True = pass, False = fail, None = ambiguous/check
        self.reason = reason
        if service_met is not None:
            self.service_met = service_met


@dataclass(frozen=True)
class Evaluation:
    verdict: str
    reasons: tuple[str, ...]
    checks: tuple[Verdict, ...]
    quoted_clause: str
    criteria_hash: str

    @property
    def checks_data(self):
        return [vars(check).copy() for check in self.checks]


class Evaluator:
    """Pure evaluation: immutable input values and an explicit IST calendar date."""

    def evaluate(self, profile: ProfileInput, post: PostInput, *, today: date,
                 clock: time | None = None) -> Evaluation:
        verdict, reasons, checks = self.screen(profile, post, today=today, clock=clock)
        return Evaluation(
            verdict, tuple(reasons), tuple(checks), self._build_quoted_clause(post),
            self.compute_criteria_hash(post, post.notification),
        )

    def screen(self, profile: ProfileInput, post: PostInput, *, today: date,
               clock: time | None = None):
        """Run the same decision logic without building a quote or a persistence hash."""
        notification = post.notification
        checks = self._run_checks(profile, post, today=today)
        verdict, reasons = self._aggregate(checks)

        # Corrigendum and cancellation check (Finding C7)
        if notification and notification.status == "cancelled":
            verdict = "not_eligible"
            reasons = ["Recruitment notification has been cancelled by the issuing authority."]
        elif notification and notification.last_date and notification.last_date < today:
            verdict = "not_eligible"
            reasons = [f"Application deadline expired on {notification.last_date}."]
        elif (notification and notification.last_date == today and notification.closing_time
              and (clock is None or clock >= notification.closing_time)):
            verdict = "check" if clock is None else "not_eligible"
            action = "Verify the closing time" if clock is None else "Applications closed"
            reasons = [f"{action} at {notification.closing_time:%H:%M} IST on {today}."]
        elif notification and notification.status not in {"new", "reviewed"}:
            verdict = "check"
            reasons = [
                f"Notification status '{notification.status}' requires verification of current terms."
            ]
        elif post.needs_review or post.confidence != "high":
            verdict = "check"
            reasons = [
                "Post extraction confidence is not verified as high — administrative verification required."
            ]
        else:
            # Finding D6: Missing deadline caps verdict at Check
            if notification and not notification.last_date:
                if verdict == "eligible":
                    verdict = "check"
                    reasons.append("Application deadline is unknown — verification required.")

        return verdict, reasons, checks

    def _run_checks(self, profile: Profile, post: Post, *, today: date) -> list[Verdict]:
        """Run every applicable check and return the list of Verdicts."""
        if post.pathways != {}:
            from eligibility.pathways import pathway_checks

            return pathway_checks(profile, post, self, today)
        def checked(name, rule):
            verdict = rule(profile, post)
            if unresolved(post, name):
                return Verdict(verdict.criterion, None,
                               f"Verify the official {name.replace('_', ' ')} requirement.")
            return verdict

        return [
            self._check_age(profile, post),
            checked("gender_restriction", self._check_gender),
            self._check_education(profile, post),
            checked("required_branch", self._check_branch),
            checked("min_percentage", self._check_percentage),
            checked("state_restriction", self._check_state),
            checked("experience", self._check_experience),
        ]

    def _check_age(self, profile: Profile, post: Post) -> Verdict:
        """Compute age against cut-off date without assuming post-specific concessions."""
        notification = post.notification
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
        if cat_clean not in KNOWN_CATEGORIES:
            return Verdict(
                "age",
                None,
                f"Unknown candidate category '{profile.category}' — verification required.",
            )

        age = self._compute_age(profile.dob, cutoff_date)

        if post.age_min is None or post.age_min > post.age_max or age < 0:
            return Verdict("age", None, "Missing or inconsistent age limits or date of birth.")
        if age < post.age_min:
            return Verdict("age", False, f"Age {age} is below minimum {post.age_min}.")
        if age <= post.age_max:
            return Verdict(
                "age",
                True,
                f"Age {age} on cut-off date {cutoff_date} is within "
                f"limits {post.age_min}–{post.age_max}.",
            )
        if profile.ex_serviceman or profile.pwd or cat_clean in {"obc", "sc", "st"}:
            return Verdict(
                "age",
                None,
                f"Age {age} exceeds the base maximum {post.age_max}. "
                "Verify the applicable age concession for this post and candidate.",
            )
        return Verdict(
            "age", False, f"Age {age} on cut-off date {cutoff_date} exceeds maximum {post.age_max}."
        )

    def _check_gender(self, profile: Profile, post: Post) -> Verdict:
        """Check gender restriction with word boundaries (Finding C2, C5)."""
        if not post.gender_restriction:
            return Verdict("gender", True, "No gender restriction specified — open to all.")

        restriction = post.gender_restriction.strip().lower()

        if re.search(r"\b(?:no|not|except|excluding|unless)\b", restriction):
            return Verdict(
                "gender", None, f"Verify gender restriction '{post.gender_restriction}'."
            )
        # Word boundary check — 'shall' will NOT match 'all' (Finding C2)
        if re.fullmatch(
            r"\b(all|any|both|male\s*(?:and|&|\/)\s*female|men\s*(?:and|&|\/)\s*women)\b",
            restriction,
        ):
            return Verdict(
                "gender", True, f"Gender restriction '{post.gender_restriction}' — open to all."
            )

        # Incomplete profile with gender-restricted post -> Check (Finding C5)
        if not profile.gender or not profile.gender.strip():
            return Verdict(
                "gender",
                None,
                f"Candidate gender not specified in profile — verification required for '{post.gender_restriction}'.",
            )

        profile_gender = profile.gender.strip().lower()

        is_male_only = bool(re.search(r"\b(?:male|men)\b", restriction)) and not bool(
            re.search(r"\b(?:female|women)\b", restriction)
        )
        is_female_only = bool(re.search(r"\b(?:female|women)\b", restriction)) and not bool(
            re.search(r"\b(?:male|men)\b", restriction)
        )

        if is_male_only:
            if re.search(r"\b(?:male|men)\b", profile_gender):
                return Verdict("gender", True, f"Gender matches: {post.gender_restriction}.")
            return Verdict(
                "gender",
                False,
                f"Gender restriction: {post.gender_restriction}. Profile: {profile.gender}.",
            )

        if is_female_only:
            if re.search(r"\b(?:female|women)\b", profile_gender):
                return Verdict("gender", True, f"Gender matches: {post.gender_restriction}.")
            return Verdict(
                "gender",
                False,
                f"Gender restriction: {post.gender_restriction}. Profile: {profile.gender}.",
            )

        if "male" in restriction and "female" in restriction:
            if profile_gender in ("male", "female", "men", "women"):
                return Verdict(
                    "gender",
                    True,
                    f"Gender restriction '{post.gender_restriction}' covers profile gender.",
                )
            return Verdict(
                "gender",
                False,
                f"Gender restriction '{post.gender_restriction}' does not match profile.",
            )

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
            return Verdict(
                "education",
                None,
                "Educational qualification requirement was not specified or unparsed in circular — manual verification required.",
            )

        # C3 & ADR-0001: Missing candidate education details return Check, NEVER Eligible
        if not profile.degree and not profile.education_level:
            return Verdict(
                "education",
                None,
                "Profile has no degree or education level set — verification required.",
            )

        candidate_level = resolve_ladder_level(profile.education_level, profile.degree)
        post_level = resolve_ladder_level(post.required_degree, post.qualification_text)

        # A level cannot establish the subject, combination or professional credential.
        def normalize(value):
            return " ".join((value or "").lower().replace(".", "").split())

        required = normalize(post.required_degree or post.qualification_text)
        candidate = normalize(profile.degree)
        generic = {
            "10th",
            "12th",
            "10+2",
            "matriculation",
            "graduate",
            "graduation",
            "bachelor",
            "bachelor's degree",
            "bachelors degree",
            "any degree",
            "degree",
            "degree (graduation) in any discipline",
            "master",
            "masters",
            "master's degree",
            "postgraduate",
            "doctorate",
        }
        named = {
            "mca",
            "btech",
            "mbbs",
            "llb",
            "barch",
            "ca",
            "bsc",
            "msc",
            "bcom",
            "mcom",
            "ba",
            "ma",
            "mba",
            "bca",
            "be",
            "me",
            "mtech",
            "phd",
        }
        if post.qualification_text and normalize(post.qualification_text) != required:
            return Verdict(
                "education",
                None,
                f"Verify additional qualification wording: {post.qualification_text}",
            )
        if required in named and candidate == required:
            return Verdict(
                "education",
                True,
                f"Degree matches: {post.required_degree or post.qualification_text}.",
            )
        if required not in generic:
            if (
                required in named
                and candidate in named
                and candidate_level
                and post_level
                and candidate_level < post_level
            ):
                return Verdict(
                    "education", False, f"Degree '{profile.degree}' is below '{required}'."
                )
            return Verdict(
                "education",
                None,
                f"Verify the specific qualification '{post.required_degree or post.qualification_text}' "
                f"against '{profile.degree or profile.education_level}'.",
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
        if re.fullmatch(r"(any|all|none|open|not applicable|n/?a|nil)", post_branch):
            return Verdict(
                "branch", True, f"Branch restriction '{post.required_branch}' — open to all."
            )

        if re.search(r"\b(any|except|excluding|not|or|and)\b", post_branch):
            return Verdict(
                "branch", None, f"Verify the branch conditions '{post.required_branch}'."
            )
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

        if cat in {"sc", "st", "obc"} or profile.pwd or profile.ex_serviceman:
            return Verdict(
                "percentage",
                None,
                f"Percentage {profile_pct}% is below the base "
                f"minimum {post.min_percentage}%. Verify applicable marks concessions.",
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

        if re.search(r"\b(no|not|excluding|except|unless)\b", restriction) and restriction not in {
            "no restriction",
            "no state restriction",
        }:
            return Verdict("state", None, f"Verify state restriction '{post.state_restriction}'.")
        # Check if explicitly state-restricted phrase: 'Open only to residents of Tamil Nadu' (Finding C2)
        is_restricted_phrase = bool(
            re.search(
                r"\b(?:only\s+to|residents?\s+of|domicile\s+of|candidates?\s+from)\b", restriction
            )
        )

        # Check genuine nationwide open patterns
        is_pan_india = bool(
            re.search(
                r"^(?:no\s+restriction|no\s+state\s+restriction|all\s+india|pan\s+india|open\s+to\s+all|open\s+across\s+india|citizen\s+of\s+india|indian\s+national|any|nil|na|none)$",
                restriction,
            )
        )

        if is_pan_india and not is_restricted_phrase:
            return Verdict(
                "state", True, f"State restriction '{post.state_restriction}' — open across India."
            )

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
            return Verdict(
                "state",
                True,
                f"State '{profile.state}' matches restriction '{post.state_restriction}'.",
            )

        return Verdict(
            "state",
            False,
            f"State '{profile.state}' does not match required state '{post.state_restriction}'.",
        )

    @staticmethod
    def duration_months(value):
        # Consume the entire expression. Ranges, alternatives and conditions
        # (e.g. post-qualification service) require additional evidence.
        value = (value or "").strip().lower()
        if value in {"fresher", "no experience", "none", "nil"}:
            return 0
        match = re.fullmatch(
            r"(?:(\d+(?:\.\d+)?)\s*(?:years?|yrs?|y))?"
            r"\s*(?:(\d+(?:\.\d+)?)\s*(?:months?|mths?|m))?",
            value,
        )
        if not match or not value:
            return None
        years, months = match.groups()
        return float(years or 0) * 12 + float(months or 0)

    def _check_experience(self, profile: Profile, post: Post) -> Verdict:
        """Check experience requirement with word boundaries and numerical parsing (Finding C2, C5)."""
        if not post.experience:
            return Verdict(
                "experience", True, "No experience requirement specified — freshers eligible."
            )

        exp_lower = post.experience.strip().lower()

        if re.fullmatch(r"no experience( required)?|nil|none|freshers?|not required", exp_lower):
            return Verdict("experience", True, f"No experience required: {post.experience}.")

        required = self.duration_months(exp_lower)
        actual = self.duration_months(profile.experience)
        if required == 0:
            return Verdict("experience", True, f"No experience required: {post.experience}.")
        if required is None or actual is None:
            return Verdict(
                "experience",
                None,
                f"Experience '{profile.experience}' vs required '{post.experience}' — needs manual review.",
            )
        if actual >= required:
            return Verdict(
                "experience",
                True,
                f"Experience {profile.experience} meets required {post.experience}.",
            )
        return Verdict(
            "experience",
            False,
            f"Experience '{profile.experience}' is below required '{post.experience}'.",
        )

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
        if post.pathways:
            from eligibility.pathways import valid_pathways

            if valid_pathways(post.pathways):
                return "Reviewed summary. " + post.pathways["reference"]
            return "Qualification evidence requires review."

        # Verbatim quote verification: must be present in raw source text (Finding C6)
        if post.source_clause:
            clause = post.source_clause.strip()
            if clause and raw_text and clause in raw_text:
                page_info = f" (Page {post.source_page})" if post.source_page else ""
                return f'Verbatim clause{page_info}: "{clause}"'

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
        if post.requirement_states or (notification and notification.ingested_by == "scraper"):
            elements.append(json.dumps(post.requirement_states, sort_keys=True))
        if notification and notification.closing_time:
            elements.append(notification.closing_time.isoformat())
        if post.pathways:
            elements.append(json.dumps(post.pathways, sort_keys=True))
            if notification:
                elements.extend([notification.url, notification.title, post.post_name])
        raw_key = "|".join(elements)
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
