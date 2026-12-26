"""UPSC 26121501212. Sufficient, documented routes under the standard age ceiling."""
from datetime import date, time, timedelta

from eligibility.evaluator import Verdict
from eligibility.experience import AREAS, MAX_PERIODS, completed_months


URL = "https://www.upsc.gov.in/uploads/2026/12/AdvtNo-15-2026-Engl-111226.pdf"

PATHWAYS = {
    "reference": (
        "UPSC 15/2026, pp. 2–3 and notes 1–5. Check credited service across offices, "
        "any applicable concessions, disability suitability and nationality. "
        "Page 4 cancels vacancy 26091202226. Previous applicants must reapply."
    ),
    "common": (
        "Verify a recognized law degree or equivalent and one of the alternatives below. "
        "Legislative drafting experience is a preference."
    ),
    "limits": {"general": 40, "ews": 40, "obc": 43, "sc": 45},
    "routes": [
        {"label": "State judicial service.", "years": 7},
        {"label": "Non-clerical state legal department post requiring a law degree.", "years": 7},
        {"label": "Central government service in legal affairs.", "years": 7},
        {"label": "Law master's degree with law teaching or research.", "years": 5},
        {"label": "Advocate or pleader practice.", "age_min": 30, "years": 7},
        {"label": "Bombay or Calcutta High Court attorney practice, including allowable "
                  "combined attorney and advocate service.", "age_min": 30, "years": 5},
    ],
}

TITLE = "UPSC 15/2026 · Assistant Legislative Counsel · 26121501212"
POST = "Assistant Legislative Counsel (Indian Legal Service IV)"
CUTOFF = date(2027, 1, 1)
OFFICES = {"judicial", "central_law", "state_law"}
PRACTICE = {"advocate", "pleader", "attorney"}


def matches(post):
    n = post.notification
    return bool(
        n and n.url == URL and n.title == TITLE and post.post_name == POST
        and n.age_cutoff_date == n.last_date == CUTOFF and n.closing_time == time(18)
        and post.pathways == PATHWAYS and post.qualification_text == PATHWAYS["common"]
        and all(getattr(post, field) is None for field in (
            "age_min", "age_max", "required_degree", "required_branch", "min_percentage",
            "experience", "gender_restriction", "state_restriction", "source_clause",
        ))
    )


def legal_periods(profile, through):
    periods = []
    history = profile.work_history
    if not isinstance(history, list) or len(history) > MAX_PERIODS:
        raise ValueError
    for row in history:
        area = row["area"]
        start = date.fromisoformat(row["start"])
        end = date.fromisoformat(row["end"]) if row["end"] is not None else through
        if (area not in AREAS or row["kind"] not in ("professional", "internship")
                or start > end or not profile.dob or start <= profile.dob):
            raise ValueError
        if row["kind"] == "professional" and start <= through:
            periods.append((area, start, min(through, end)))
    return periods


def counsel_checks(profile, evaluator, today):
    # The closing day ends after applications close. Count only fully elapsed days.
    through = min(today, CUTOFF) - timedelta(days=1)
    age = evaluator._compute_age(profile.dob, CUTOFF) if profile.dob else None
    category = (profile.category or "").lower().strip()
    # A category label alone does not prove entitlement to a reserved seat or extra years.
    ordinary = (age is not None and 0 <= age <= 40 and category in PATHWAYS["limits"]
                and not profile.pwd and not profile.ex_serviceman)
    age_note = (f"Age {age} on {CUTOFF}. Standard ceiling 40. "
                if age is not None else "Supply date of birth. ")
    if not ordinary:
        age_note += ("Confirm any applicable concession, category documents and suitability "
                     "against pages 1–2 and 12–16.")
    award, masters = profile.law_degree_date, profile.law_masters_date
    # A very early award calls for a chronology check, never a new eligibility limit.
    degree = bool(profile.dob and award and evaluator._compute_age(profile.dob, award) >= 18
                  and award <= through
                  and (not masters or award <= masters <= through))
    checks = [
        Verdict("age", True if ordinary else None, age_note),
        Verdict("nationality", True if profile.indian_citizen is True else None,
                "Indian citizenship declared (page 7)." if profile.indian_citizen else
                "Check nationality and applicable eligibility certificates on page 7."),
        Verdict("common requirements", True if degree else None,
                f"Recognized law degree declared on {award}." if degree else
                "Check the law degree dates, chronology and recognition or equivalent credentials."),
    ]
    try:
        periods = legal_periods(profile, through)
    except (KeyError, ValueError, TypeError):
        return checks + [Verdict("legal service", None, "Check work history and dates.")]

    def months(areas, since):
        if not since or not degree:
            return 0
        return completed_months([(max(start, since), end) for area, start, end in periods
                                 if area in areas and end >= since])

    # Pages 2–3, notes 2–5. Credit overlapping dates once. Require actual service
    # in the chosen route. Earlier or discretionary credit stays open for review.
    office = months(OFFICES, award)
    combined = months(OFFICES | PRACTICE, award)
    teaching = months({"academic_law"}, masters)
    practitioner = months(OFFICES | {"advocate", "pleader"}, award)
    attorney = months(OFFICES | {"attorney", "advocate"}, award)
    aged = age is not None and age >= 30
    office_or_academic = (office > 0 and combined >= 84) or teaching >= 60
    practice_duration = (
        (months({"advocate", "pleader"}, award) > 0 and practitioner >= 84)
        or (months({"attorney"}, award) > 0 and attorney >= 60)
    )
    supported = office_or_academic or (aged and practice_duration)
    documented = profile.documented_legal_service is True
    detail = (f"Through {through}, counting completed months after the relevant degree. "
              f"Government or judicial service {office}, with practice {combined}/84. "
              f"Law teaching or research after a law master's {teaching}/60. "
              f"Practitioner routes require age 30 and actual practice in the route. "
              f"Advocate or pleader with office credit {practitioner}/84. "
              f"Qualifying attorney with allowable credit {attorney}/60. ")
    if practice_duration and not aged and not office_or_academic:
        detail += "The required practice duration is covered but the minimum age of 30 needs review. "
    if not supported:
        detail += "Check other service credit or discretionary relaxation with UPSC. "
    if not documented:
        detail += "Confirm qualifying full-time service and supporting documents on your profile."
    duration_met = office_or_academic or practice_duration
    checks.append(Verdict("legal service", True if supported and documented else None, detail,
                          service_met=duration_met if profile.work_history and degree else None))
    checks.append(Verdict(
        "evidence", True, "UPSC 15/2026 pages 2–4, 6–8 and 11. Based on declarations. "
        "UPSC verifies documents and may shortlist. Apply afresh even if you applied to 26091202226."
    ))
    return checks



