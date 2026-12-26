"""Clause boundaries for the 35 remaining North-Eastern Region subjects.

Offsets refer to the normalized text of a verified subject in the Phase XIV
manifest. Never infer these patterns for other advertisements or cycles.
"""

import re

# Marker, alternative (0 means shared), role of the clause.
BOUNDARIES = {
    "NE10126": [("1.", 0, "education"), ("2.", 0, "training")],
    "NE10226": [("Three year", 0, "education")],
    "NE10326": [
        ("Matriculation", 1, "education"), ("or Diploma in Sericulture", 2, "education"),
        ("or Diploma in Textiles", 3, "education"), ("or an equivalent", 4, "unresolved"),
    ],
    "NE10426": [
        ("(a)", 1, "education"), ("(ii)", 1, "education"),
        ("with registration", 1, "licence"), ("OR (b)", 2, "education"),
    ],
    "NE11326": [("Pass matriculation", 1, "education"), ("or Industrial Training", 2, "training")],
}
INSTRUCTORS = frozenset(f"NE{i}26" for i in range(115, 145))


def segments(code, text):
    if code in BOUNDARIES:
        starts = [(text.index(marker), scope, kind) for marker, scope, kind in BOUNDARIES[code]]
        return [
            (start, end, scope, kind, None)
            for (start, scope, kind), end in zip(starts, [x[0] for x in starts[1:]] + [len(text)])
        ]
    if code not in INSTRUCTORS:
        raise ValueError("Unknown North-Eastern subject")
    # 'or' inside the discipline list cannot separate the qualification
    # from its experience. Only the three numbered parts are route boundaries.
    starts = [0, *(m.start() for m in re.finditer(r"\bOR \(?ii{1,2}\)", text)), len(text)]
    if len(starts) != 4:
        raise ValueError("Instructor alternatives changed")
    spans = []
    for scope, (start, end, number) in enumerate(
        zip(starts[:-1], starts[1:], ("one", "two", "three"), strict=True), 1
    ):
        match = re.search(rf"\bwith {number}-? years?['’]? experience\b", text[start:end])
        if not match:
            raise ValueError("Instructor experience changed")
        split = start + match.start()
        # Missing conjunctions in these diploma clauses need manual interpretation.
        kind = "unresolved" if scope == 2 and code in {"NE11526", "NE12726", "NE14126"} else "education"
        spans.append((start, split, scope, kind, None))
        spans.append((split, end, scope, "experience", scope * 12))
    return spans
