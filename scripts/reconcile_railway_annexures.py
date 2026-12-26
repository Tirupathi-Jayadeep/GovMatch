"""Cross-check official post allocations against board transcriptions. JE is research only."""
import csv
import json
from collections import defaultdict
from pathlib import Path

REVIEW = Path(__file__).resolve().parents[1] / "docs" / "review"
COLUMNS = ("UR", "SC", "ST", "OBC", "EWS", "total")
# Number of boards, then printed or independently summed national counts.
EXPECTED = {
    "03/2026": (21, 50, 19, 12, 29, 9, 119),
    "04/2026": (21, 1699, 624, 363, 913, 394, 3993),
    "05/2026": (20, 255, 106, 69, 113, 46, 590),
    "06/2026": (21, 1517, 553, 300, 873, 305, 3548),
    "07/2026": (21, 686, 258, 167, 414, 163, 1688),
    "08/2026": (21, 542, 176, 104, 296, 147, 1265),
    "09/2026": (16, 98, 26, 14, 41, 12, 191),
    "04-revision": (21, 1898, 703, 404, 1041, 441, 4487),
}


def official_rows(root):
    groups = defaultdict(dict)
    with (root / "railway-official-posts-2026.csv").open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (row["cen"], row["board"])
            unit = (row["post"], row["railway"])
            if unit in groups[key] or key[0] == "04/2026":
                raise ValueError("Duplicate or unverified post")
            numbers = {k: int(v) for k, v in row.items() if k not in
                       ("cen", "board", "post", "railway", "status") and v != ""}
            gap = numbers["total"] - sum(numbers[c] for c in COLUMNS[:-1])
            if min(numbers.values()) < 0 or gap != int(key == ("05/2026", "RANCHI") and unit == ("1", "SER")):
                raise ValueError("Unexpected vertical conflict")
            groups[key][unit] = numbers
    return groups


def reconcile(root=REVIEW):
    official = official_rows(root)
    count = sum(map(len, official.values()))
    groups = defaultdict(dict)
    issues = []
    for filename, revision in (("railway-annexure-b-2026.csv", False),
                               ("railway-je-revision-unverified.csv", True)):
        with (root / filename).open(encoding="utf8", newline="") as stream:
            for row in csv.DictReader(stream):
                key, board = ("04-revision" if revision else row["cen"]), row["board"]
                if not board or key not in EXPECTED or board in groups[key] or None in row:
                    raise ValueError(f"Invalid or duplicate board {key} {board}")
                values = tuple(int(row[c]) for c in COLUMNS)
                if min(values) < 0:
                    raise ValueError("Negative allocation")
                if sum(values[:-1]) != values[-1]:
                    issues.append([key, board, "vertical_conflict", sum(values[:-1]), values[-1]])
                if not revision and key != "04/2026":
                    name = "BANGALORE" if (key, board) == ("06/2026", "BENGALURU") else board
                    units = official.pop((key, name))
                    fields = set().union(*(r.keys() for r in units.values()))
                    for field in fields:
                        if sum(r[field] for r in units.values()) != int(row[field]):
                            raise ValueError(f"{key} {name} {field} differs from official post totals")
                elif not revision and (not row["backlog_MD"] or row["status"] != "unverified"):
                    raise ValueError("Check JE horizontal data and provenance")
                groups[key][board] = values
    if official or count != 416:
        raise ValueError("Official post coverage changed")
    totals = {}
    for key, expected in EXPECTED.items():
        group = groups[key]
        actual = (len(group), *(sum(column) for column in zip(*group.values())))
        if actual != expected:
            raise ValueError(f"{key} board counts or national columns changed")
        totals[key] = actual[-1]
    if groups["04/2026"].keys() != groups["04-revision"].keys():
        raise ValueError("Different JE board sets")
    return {"authority_verified": False, "official_post_rows": count, "official_board_rows": 120,
            "candidate_use": False, "totals": totals,
            "issues": issues, "je_revision_delta": totals["04-revision"] - totals["04/2026"]}


if __name__ == "__main__":
    print(json.dumps(reconcile(), indent=2))
