"""Database-free differential oracle for the unchanged FastAPI eligibility engine.

Used only by tests/the parity CLI; the Django application never imports this module.
Golden labels are read unchanged. Candidate/context fixtures are explicit additions
because the existing dataset contains extraction labels, not expected verdicts.
"""

import hashlib
import json
from dataclasses import asdict, replace
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput

GOLDEN_PATH = Path(__file__).resolve().parent.parent / "data" / "golden_set.json"
PARITY_DATE = date(2026, 7, 1)


class RecordingSession:
    """Execute the original check_post control flow without connecting any database."""

    def exec(self, statement):
        return SimpleNamespace(first=lambda: None)

    def add(self, obj):
        pass

    def commit(self):
        pass

    def refresh(self, obj):
        pass


def candidate_cases():
    base = ProfileInput(
        dob=date(2000, 7, 1),
        category="General",
        gender="Male",
        degree="B.Tech",
        education_level="Bachelor",
        branch="Computer Science",
        percentage=65,
        state="Tamil Nadu",
        experience="2 years",
    )
    variants = {
        "complete": {},
        "underage": {"dob": date(2012, 7, 1)},
        "overage": {"dob": date(1980, 7, 1)},
        "age30": {"dob": date(1996, 7, 1)},
        "before_birthday": {"dob": date(1996, 7, 2)},
        "one_day_older": {"dob": date(1996, 6, 30)},
        "obc": {"dob": date(1993, 7, 1), "category": "OBC"},
        "sc": {"dob": date(1991, 7, 1), "category": "SC", "percentage": 56},
        "st": {"dob": date(1991, 7, 1), "category": "ST", "percentage": 56},
        "pwd_general": {"dob": date(1986, 7, 1), "pwd": True},
        "pwd_obc": {"dob": date(1983, 7, 1), "category": "OBC", "pwd": True},
        "pwd_sc": {"dob": date(1981, 7, 1), "category": "SC", "pwd": True},
        "ex_serviceman": {"dob": date(1980, 7, 1), "ex_serviceman": True},
        "no_dob": {"dob": None},
        "no_category": {"category": None},
        "unknown_category": {"category": "Unclassified"},
        "no_education": {"degree": None, "education_level": None},
        "10th": {"degree": "10th", "education_level": "10th"},
        "master": {"degree": "M.Sc", "education_level": "Master"},
        "cgpa": {"percentage": None, "cgpa": 8.0},
        "no_marks": {"percentage": None},
        "no_branch": {"branch": None},
        "other_branch": {"branch": "Mechanical Engineering"},
        "no_gender": {"gender": None},
        "female": {"gender": "Female"},
        "no_state": {"state": None},
        "other_state": {"state": "Kerala"},
        "no_experience": {"experience": None},
        "fresher": {"experience": "Fresher"},
        "months": {"experience": "18 months"},
        "mixed_units": {"experience": "1 year 6 months"},
    }
    return [(name, replace(base, **values)) for name, values in variants.items()]


def golden_cases():
    records = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    notice = NotificationInput(
        age_cutoff_date=PARITY_DATE, last_date=PARITY_DATE + timedelta(days=30)
    )
    cases = []
    for record in records:
        for index, expected in enumerate(record["expected_posts"]):
            allowed = {
                key: value
                for key, value in expected.items()
                if key in PostInput.__dataclass_fields__
            }
            post = PostInput(notification=notice, confidence="high", **allowed)
            for context in (
                "verified",
                "missing_dates",
                "expired",
                "cancelled",
                "corrigendum",
                "error",
                "low_confidence",
                "needs_review",
            ):
                variant = post
                if context == "missing_dates":
                    variant = replace(post, notification=NotificationInput())
                elif context == "expired":
                    variant = replace(
                        post,
                        notification=replace(notice, last_date=PARITY_DATE - timedelta(days=1)),
                    )
                elif context in {"cancelled", "corrigendum", "error"}:
                    variant = replace(post, notification=replace(notice, status=context))
                elif context == "low_confidence":
                    variant = replace(post, confidence="low")
                elif context == "needs_review":
                    variant = replace(post, needs_review=True)
                cases.append((f"golden/{record['notification_id']}/{index}/{context}", variant))
    return records, cases


def supplemental_cases():
    notice = NotificationInput(age_cutoff_date=PARITY_DATE, last_date=PARITY_DATE)
    base = PostInput(
        notification=notice, age_min=18, age_max=30, required_degree="Bachelor", confidence="high"
    )
    variants = {
        "marks": {"min_percentage": 60},
        "marks_relaxation": {"min_percentage": 60, "description": "SC/ST marks relaxation"},
        "branch_botany": {"required_branch": "Botany"},
        "branch_metallurgy": {"required_branch": "Metallurgy"},
        "branch_list": {"required_branch": "Computer Science, Electronics"},
        "partial_branch": {"required_branch": "Computer Science Engineering"},
        "female_only": {"gender_restriction": "Female only"},
        "gender_unknown": {"gender_restriction": "shall"},
        "domicile": {"state_restriction": "Open only to residents of Tamil Nadu"},
        "experience": {"experience": "10 years"},
        "mixed_experience": {"experience": "1 year 6 months"},
        "unknown_experience": {"experience": "relevant professional experience"},
        "specialized_degree": {"required_degree": "MCA"},
        "unknown_qualification": {"required_degree": None},
        "verified_clause": {
            "source_clause": "Age 18 to 30.",
            "source_page": 2,
            "notification": replace(notice, raw_text="Official: Age 18 to 30."),
        },
        "unverified_clause": {
            "source_clause": "Fabricated excerpt",
            "notification": replace(notice, raw_text="Official notice"),
        },
        "no_raw_text_clause": {"source_clause": "Clause without source text"},
    }
    return [(f"supplemental/{name}", replace(base, **values)) for name, values in variants.items()]


def compare_case(profile, post, *, today=PARITY_DATE):
    # Import the unchanged source only in this oracle, never in runtime services.
    from app.engine.eligibility import EligibilityEngine

    candidate = SimpleNamespace(**asdict(profile), id=1, user_id=None)
    values = {key: value for key, value in asdict(post).items() if key != "notification"}
    notice = SimpleNamespace(**asdict(post.notification)) if post.notification else None
    vacancy = SimpleNamespace(**values, notification=notice, notification_id=1, id=1)
    original = EligibilityEngine(RecordingSession())
    with patch("app.engine.eligibility.today_ist", return_value=today):
        legacy_result = original.check_post(candidate, vacancy)
    legacy = {
        "verdict": legacy_result.verdict,
        "reasons": legacy_result.reasons,
        "checks": [vars(check) for check in original._run_checks(candidate, vacancy)],
        "quoted_clause": legacy_result.quoted_clause,
        "criteria_hash": legacy_result.criteria_hash,
    }
    result = Evaluator().evaluate(profile, post, today=today)
    integrated = {
        "verdict": result.verdict,
        "reasons": "; ".join(result.reasons) if result.reasons else None,
        "checks": result.checks_data,
        "quoted_clause": result.quoted_clause,
        "criteria_hash": result.criteria_hash,
    }
    return {
        field: {"original": legacy[field], "django": integrated[field]}
        for field in legacy
        if legacy[field] != integrated[field]
    }


def run_parity():
    records, golden = golden_cases()
    candidates = candidate_cases()
    supplemental = supplemental_cases()
    mismatches = []
    for name, post in golden + supplemental:
        for candidate_name, profile in candidates:
            difference = compare_case(profile, post)
            if difference:
                mismatches.append({"case": f"{name}/{candidate_name}", "differences": difference})
    # Pin the entire legacy comparison (including reasons and quotes), so any
    # drift in either engine still fails verification. Keep all diffs available.
    digest = hashlib.sha256(json.dumps(mismatches, sort_keys=True).encode()).hexdigest()
    return {
        "matches_v2_baseline": digest
        == "e25fef2a8641af7068d1cb7e3a1db72d2a1613921c6d76573b3a3b8c73c982f9",
        "golden_notifications": len(records),
        "candidate_variants": len(candidates),
        "golden_comparisons": len(golden) * len(candidates),
        "supplemental_comparisons": len(supplemental) * len(candidates),
        "mismatches": mismatches,
    }
