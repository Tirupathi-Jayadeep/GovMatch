"""Source-bound SSC clause annotations for staff. These cannot authorize publication."""

from collections import defaultdict
from hashlib import sha256

from recruitment.ingestion.ssc_manifest import SUBJECTS
from recruitment.ingestion.ssc_northeast import BOUNDARIES, INSTRUCTORS, segments

KINDS = frozenset({
    "education", "experience", "skill", "licence", "training", "physical",
    "condition", "preference", "mixed", "unresolved",
})


def annotations(code, text):
    if code in BOUNDARIES or code in INSTRUCTORS:
        return segments(code, text)
    from recruitment.ingestion.ssc_central import RULES as central
    from recruitment.ingestion.ssc_north import RULES as north
    from recruitment.ingestion.ssc_west import RULES as west

    matches = [rules[code] for rules in (central, north, west) if code in rules]
    if len(matches) != 1:
        raise ValueError(f"Missing or duplicate clause map for {code}")
    return matches[0]


def group_clauses(text, spans):
    """Keep numbering and separators. Reject even small unlabelled fragments."""
    groups = defaultdict(list)
    cursor = 0
    for start, end, scope, kind, months in spans:
        if not (
            type(start) is int and type(end) is int and cursor <= start < end <= len(text)
            and not text[cursor:start].strip() and text[start:end].strip()
            and type(scope) is int and 0 <= scope <= 30 and kind in KINDS
            and (months is None or (
                kind == "experience" and type(months) is int and 0 < months <= 1200
            ))
        ):
            raise ValueError(f"Invalid qualification clause at {start}")
        groups[scope].append({
            "start": start, "end": end, "kind": kind, "text": text[start:end].strip(),
            "months": months,
        })
        cursor = end
    if not groups or text[cursor:].strip():
        raise ValueError("Incomplete qualification coverage")
    common = groups.pop(0, [])
    if sorted(groups) != list(range(1, len(groups) + 1)):
        raise ValueError("Nonconsecutive qualification alternatives")
    return {
        "common": common,
        "alternatives": [{"number": number, "clauses": groups[number]} for number in sorted(groups)],
        "ambiguous": any(c["kind"] in {"mixed", "unresolved"} for part in [common, *groups.values()]
                         for c in part),
    }


def structure(code, subject):
    key, digest = SUBJECTS[code]
    if (subject["id"] != key or subject["sha256"] != digest
            or sha256(subject["description"].encode()).hexdigest() != digest):
        raise ValueError("Qualification version does not match clause map")
    text = " ".join(subject["description"].split())
    return group_clauses(text, annotations(code, text))


def clause_groups(structure):
    if structure["common"]:
        yield "Common conditions", structure["common"]
    for route in structure["alternatives"]:
        yield f"Alternative {route['number']}", route["clauses"]
