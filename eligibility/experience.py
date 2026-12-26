"""Conservative time comparisons for self-reported work. No eligibility verdicts."""

from datetime import date, timedelta


AREAS = {
    "other": "Other professional work",
    "software": "Software engineering",
    "lead": "Production systems technical lead or architect",
    "fullstack": "Full-stack development",
    "frontend": "Front-end development",
    "data": "Data engineering",
    "ml": "Machine learning or AI engineering",
    "testing": "Software testing and quality assurance",
    "automation": "Production web and API test automation",
    "women_projects": "Work on women's issues in government or non-government projects",
    "security_staff": "Security personnel in a district or state government or reputed organisation",
    "judicial": "State judicial service",
    "state_law": "State legal department, non-clerical post requiring a law degree",
    "central_law": "Central government legal affairs service",
    "academic_law": "Teaching or research in law",
    "advocate": "Practice as an advocate",
    "pleader": "Practice as a pleader",
    "attorney": "Attorney practice in the Bombay or Calcutta High Court",
}
PARENT = {
    "lead": "software", "automation": "testing", "frontend": "software", "fullstack": "software",
}
MAX_PERIODS = 30


def valid_scope(scope):
    if not isinstance(scope, dict) or not set(scope) <= {"area", "duty", "duty_years", "no_interns"}:
        return False
    area = scope.get("area")
    if not isinstance(area, str) or area not in {*AREAS, "professional"}:
        return False
    if type(scope.get("no_interns", False)) is not bool:
        return False
    if "duty" in scope or "duty_years" in scope:
        return (
            scope.get("duty") in ("lead", "automation")
            and PARENT[scope["duty"]] == area
            and type(scope.get("duty_years")) is int and 0 < scope["duty_years"] <= 100
        )
    return True


def completed_months(periods):
    """Merge intersecting or adjacent inclusive periods before rounding each span down."""
    merged = []
    for start, end in sorted(periods):
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    months = 0
    for start, end in merged:
        stop = end + timedelta(days=1)
        months += (stop.year - start.year) * 12 + stop.month - start.month
        # If the anniversary day is absent, require the shorter month to finish.
        # For a leap-day start, Feb 27 as the last worked day is too early.
        if stop.day < start.day:
            months -= 1
    return months


def compare_service(history, route, today, *, cutoff=None, dob=None):
    """Compare dated duties through the last fully elapsed day, respecting an inclusive service cutoff."""
    through = today - timedelta(days=1)
    if cutoff is not None:
        through = min(through, cutoff)
    scope = route["scope"]
    relevant, nested = [], []
    internships = after_cutoff = False
    invalid = (None, ["Work history needs review. Check dates and duties."])
    if not isinstance(history, list) or not 0 < len(history) <= MAX_PERIODS:
        return invalid
    try:
        for entry in history:
            start = date.fromisoformat(entry["start"])
            end = date.fromisoformat(entry["end"]) if entry["end"] is not None else today
            kind, area = entry["kind"], entry["area"]
            if (start > end or start > today or (dob and start <= dob) or area not in AREAS
                    or kind not in ("professional", "internship")):
                return invalid
            if start > through:
                after_cutoff = True
                continue
            if kind == "internship":
                internships = True
                continue
            period = (start, min(end, through))
            if scope["area"] in ("professional", area, PARENT.get(area)):
                relevant.append(period)
            if area == scope.get("duty"):
                nested.append(period)
    except (KeyError, TypeError, ValueError):
        return invalid

    def describe(area, periods, years):
        label = AREAS.get(area, "Professional work")
        months, required = completed_months(periods), years * 12
        short = required - months
        status = "duration covered" if short <= 0 else f"short by {short} month{'s' if short != 1 else ''}"
        return months >= required, f"{label}: {months} complete months reported, {required} required ({status})."

    comparisons = [describe(scope["area"], relevant, route["years"])]
    if "duty" in scope:
        comparisons.append(describe(scope["duty"], nested, scope["duty_years"]))
    notes = [note for _, note in comparisons]
    if after_cutoff:
        notes.append("Periods starting after the comparison date were omitted.")
    if internships:
        notes.append("Internships excluded by this post." if scope.get("no_interns")
                     else "Internships omitted pending verification of credit.")
    notes.append(f"Compared through {through}. Verify duties and credited dates.")
    if cutoff is None:
        notes.append("Official experience cutoff unverified.")
    else:
        notes.append(f"Listed experience cutoff {cutoff}.")
    return all(met for met, _ in comparisons), notes
