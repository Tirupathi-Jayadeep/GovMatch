"""Evidence-backed alternatives for manual verification, never an automatic award."""

import re
from datetime import date

from eligibility.evaluator import KNOWN_CATEGORIES
from eligibility.experience import compare_service, valid_scope


def _iso(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (ValueError, TypeError):
        return False


def _windows(data):
    if not isinstance(data, dict) or "base" not in data or set(data) - KNOWN_CATEGORIES - {"base"}:
        return False
    for bounds in data.values():
        if (not isinstance(bounds, list) or len(bounds) != 2
                or not all(map(_iso, bounds)) or bounds[0] > bounds[1]):
            return False
    # Concessions only extend the older end of this type of window.
    earliest, latest = data["base"]
    return all(start <= earliest and end == latest for start, end in data.values())


def valid_pathways(data):
    def label(value):
        return isinstance(value, str) and 0 < len(value.strip()) <= 600

    def years(value):
        return type(value) is int and 0 < value <= 100

    def choices(values):
        return isinstance(values, list) and 1 <= len(values) <= 50 and all(map(label, values))

    required = {"reference", "common", "limits", "routes"}
    optional = {"dob_windows", "domicile", "qualification_cutoff", "experience_cutoff",
                "age_references", "marks"}
    if not isinstance(data, dict) or not required <= set(data) <= required | optional:
        return False
    routes, limits = data["routes"], data["limits"]
    if "marks" in data:
        marks = data["marks"]
        if (not isinstance(marks, dict) or "general" not in marks or len(marks) < 2
                or set(marks) - {"general", "sc", "st", "obc", "ews"}
                or any(type(v) not in (int, float) or not 0 < v <= 100 for v in marks.values())
                or any(v > marks["general"] for v in marks.values())):
            return False
    return (
        label(data["reference"]) and label(data["common"])
        and ("dob_windows" not in data or (not limits and _windows(data["dob_windows"])))
        and ("age_references" not in data or (
            not limits and "dob_windows" not in data
            and isinstance(data["age_references"], dict)
            and 2 <= len(data["age_references"]) <= 5
            and all(label(key) and _iso(value) for key, value in data["age_references"].items())
            and len(set(data["age_references"].values())) == len(data["age_references"])
        ))
        and ("domicile" not in data or choices(data["domicile"]))
        and ("qualification_cutoff" not in data or _iso(data["qualification_cutoff"]))
        and ("experience_cutoff" not in data or _iso(data["experience_cutoff"]))
        and isinstance(limits, dict)
        and all(k in {"general", "ews", "obc", "sc", "st"} and years(v)
                for k, v in limits.items())
        and isinstance(routes, list) and 1 <= len(routes) <= 30
        and all(
            isinstance(route, dict)
            and set(route) <= {"label", "years", "age_min", "scope", "degrees", "branches"}
            and all(choices(v) for k, v in route.items() if k in ("degrees", "branches"))
            and label(route.get("label"))
            and all(years(v) for k, v in route.items() if k in ("years", "age_min"))
            and ("scope" not in route or (
                "years" in route and valid_scope(route["scope"])
                and route["scope"].get("duty_years", 0) <= route["years"]
            ))
            for route in routes
        )
    )


def _birth_note(profile, windows):
    def compare(key):
        start, end = windows[key]
        status = "unknown"
        if profile.dob:
            status = "within" if start <= profile.dob.isoformat() <= end else "outside"
        return f"{key.upper()} birth window {start} to {end} inclusive ({status})."

    category = (profile.category or "").strip().lower()
    notes = [compare("base")]
    if category in KNOWN_CATEGORIES and category in windows:
        notes.append(compare(category))
    else:
        notes.append("No separate category window verified.")
    if profile.pwd or profile.ex_serviceman:
        notes.append("Disability or service concessions need separate evidence.")
    return " ".join(notes)


_DEGREE_LABEL = re.compile(
    r"(?:[bm]\.? *(?:tech|e|sc|c\.? *a)|l\.? *l\.? *[bm])\.?",
    re.IGNORECASE | re.ASCII,
)


def _compare_label(name, value, choices):
    def normalize(label):
        label = " ".join(label.split())
        # Only fold punctuation inside a complete, recognized abbreviation.
        # A slash, specialization or honours suffix may change the requirement.
        if name == "Degree" and _DEGREE_LABEL.fullmatch(label):
            label = label.replace(".", "").replace(" ", "")
        return label.casefold()

    status = "unspecified"
    if value and value.strip():
        status = ("label matches" if normalize(value) in map(normalize, choices)
                  else "no exact label match, verify equivalence")
    return f"{name}: {', '.join(choices)} ({status})."


def pathway_checks(profile, post, evaluator, today):
    from eligibility.counsel import counsel_checks, matches
    from eligibility.evaluator import Verdict

    data = post.pathways
    if not valid_pathways(data):
        return [Verdict("evidence", None, "Invalid qualification evidence. Review the source.")]
    if matches(post) and (profile.law_degree_date or profile.documented_legal_service):
        return counsel_checks(profile, evaluator, today)
    cutoff = post.notification.age_cutoff_date if post.notification else None
    age = evaluator._compute_age(profile.dob, cutoff) if cutoff and profile.dob else None
    if age is not None and age < 0:
        age = None
    limit = data["limits"].get((profile.category or "").strip().lower())
    if "age_references" in data:
        age_note = "The documents use different age dates. Confirm which date applies."
        if (not cutoff and profile.dob and profile.dob <= today and post.age_min is not None
                and post.age_max is not None and 0 <= post.age_min <= post.age_max):
            comparisons = []
            for label, value in sorted(data["age_references"].items(), key=lambda pair: pair[1]):
                years = evaluator._compute_age(profile.dob, date.fromisoformat(value))
                if years < 0:
                    comparisons.append(f"{label} ({value}) predates the declared birth date.")
                    continue
                state = "within" if post.age_min <= years <= post.age_max else "outside"
                comparisons.append(f"{label} ({value}) gives age {years}, {state} "
                                   f"{post.age_min}–{post.age_max} before concessions.")
            age_note += " " + " ".join(comparisons)
        else:
            age_note += " Verify the birth date and conflicting evidence before comparison."
    elif "dob_windows" in data:
        age_note = _birth_note(profile, data["dob_windows"])
    elif post.age_max and not data["limits"] and profile.dob and profile.dob <= today:
        reference = cutoff or today
        years = evaluator._compute_age(profile.dob, reference)
        comparison = "above" if years > post.age_max else "within"
        if years < 0:
            age_note = "Check the date of birth and age cutoff."
        elif cutoff:
            age_note = (f"Age {years} on {cutoff} is {comparison} the listed maximum "
                        f"of {post.age_max}. Verify the applicable age rules.")
        else:
            age_note = (f"Current age {years} on {today} is {comparison} the listed maximum "
                        f"of {post.age_max}. The official age cutoff is unknown. "
                        "This comparison is for reference only.")
    elif age is None or limit is None:
        age_note = "Verify the category and age at the official cutoff."
    else:
        comparison = "within" if age <= limit else "above"
        age_note = f"Age {age} on {cutoff} is {comparison} the listed category maximum of {limit}."
    checks = [
        Verdict("age", None, age_note + " Check reservation and any additional concessions."),
        Verdict("common requirements", None, data["common"] + " Profile qualification: "
                + (profile.degree or profile.education_level or "unspecified") + "."),
    ]
    if "domicile" in data:
        checks.append(Verdict(
            "domicile", None, _compare_label("Required domicile", profile.state, data["domicile"])
            + " A profile state cannot establish domicile. Verify the required certificate."
        ))
    if "qualification_cutoff" in data:
        checks.append(Verdict(
            "qualification cutoff", None,
            f"Verify qualification completion by {data['qualification_cutoff']}."
        ))
    duration = evaluator.duration_months(profile.experience)
    service_cutoff = date.fromisoformat(data["experience_cutoff"]) if "experience_cutoff" in data else None
    for index, route in enumerate(data["routes"], 1):
        service_met = None
        notes = [route["label"]]
        if "degrees" in route:
            notes.append(_compare_label("Degree", profile.degree, route["degrees"]))
        if "branches" in route:
            notes.append(_compare_label("Branch", profile.branch, route["branches"]))
        if "age_min" in route:
            minimum = route["age_min"]
            status = "unknown" if age is None else "met" if age >= minimum else "below minimum"
            notes.append(f"Minimum age {minimum} for this route only ({status}).")
        if "scope" in route and profile.work_history:
            service_met, details = compare_service(
                profile.work_history, route, today, cutoff=service_cutoff, dob=profile.dob,
            )
            notes.extend(details)
        elif "years" in route:
            years = route["years"]
            if duration is None:
                outcome = "profile duration unclear"
            elif duration < years * 12:
                outcome = "reported duration falls short"
            else:
                outcome = "reported duration sufficient, verify type and dates of service"
            unit = "year" if years == 1 else "years"
            notes.append(f"Requires {years} {unit} ({outcome}).")
            if "scope" in route:
                notes.append("Add dated duties to compare relevant service. Total experience alone cannot establish it.")
                if route["scope"].get("no_interns"):
                    notes.append("Exclude internships from the total.")
        criterion = "experience" if "years" in route else "qualification"
        if len(data["routes"]) > 1:
            criterion = f"alternative {index}"
        checks.append(Verdict(criterion, None, " ".join(notes), service_met=service_met))
    checks.append(Verdict("evidence", None, data["reference"]))
    return checks
