"""Trace the two original APPSC grid conflicts without assigning uncertain seats."""
import hashlib
import io
import json
from itertools import combinations_with_replacement


def grid(files, suffix, page, heading):
    import pdfplumber
    from benchmark_notifications import manifest

    record, = [row for row in manifest() if row["official_url"].endswith(suffix)]
    data = files[record["sha256"]].read_bytes()
    if hashlib.sha256(data).hexdigest() != record["sha256"]:
        raise ValueError("APPSC source changed")
    with pdfplumber.open(io.BytesIO(data), pages=[page]) as doc:
        table, = [t for t in doc.pages[0].extract_tables() if t[0][0] == heading]
    return table


def count(cell):
    if cell == "-":
        return 0
    if not cell or not cell.isdigit():
        raise ValueError("Unreadable count")
    return int(cell)


def gst_alternatives(oc, sc):
    """Enumerate allocations under printed subtotals, holding other communities fixed."""
    capacity = [a + b for a, b in zip(oc, sc, strict=True)]
    if len(capacity) != 12 or sum(capacity[::2]) != 5 or sum(capacity[1::2]) != 18:
        raise ValueError("Unexpected combined OC and SC-II capacities")
    alternatives = []
    for pair in combinations_with_replacement(range(1, 12, 2), 2):
        seats = [pair.count(i) for i in range(12)]
        remaining = [a - b for a, b in zip(capacity, seats)]
        if min(remaining) >= 0:
            alternatives.append((remaining, seats))
    if not alternatives:
        raise ValueError("No feasible allocation under printed subtotals")
    changes = []
    for column, zone in enumerate(("I", "II", "III", "IV", "V", "VI")):
        for offset, kind in enumerate(("open", "local")):
            i = 2 * column + offset
            for group, (name, original) in enumerate((("OC", oc), ("SC-II", sc))):
                counts = {original[i], *(rows[group][i] for rows in alternatives)}
                if min(counts) == 0 < max(counts):
                    changes.append(dict(zone=zone, kind=kind, community=name,
                                        printed=original[i], possible=sorted(counts)))
    return dict(subtotal_solutions=len(alternatives), availability_conflicts=changes)


def reconcile(gst, forest):
    zones = gst[0][1:13:2]
    if zones != ["Zone-" + k for k in ("I", "II", "III", "IV", "V", "VI")]:
        raise ValueError("Unexpected zone headers")
    report = {}
    vectors = []
    for name in ("OC", "SC Gr-II"):
        row, = [r for r in gst if r[0] == name]
        cells = row[1:13]
        # The two blanks are constrained by the zero Zone IV totals.
        if cells[6:8] == ["", ""] and gst[-1][7:9] == ["-", "-"]:
            cells[6:8] = ["-", "-"]
        computed = [sum(map(count, cells[offset::2])) for offset in (0, 1)]
        vectors.append(list(map(count, cells)))
        printed = list(map(count, row[13:15]))
        if sum(computed) != count(row[15]) or sum(printed) != count(row[15]):
            raise ValueError("Category grand total changed")
        report[name] = dict(printed=printed, computed=computed, conflict=printed != computed)

    if [r["printed"] for r in report.values()] != [[5, 16], [0, 2]]:
        raise ValueError("Reassess revised subtotals")
    for i in range(1, 13):
        fixed = sum(count(r[i]) for r in gst[2:-1] if r[0] not in report)
        if fixed + sum(v[i - 1] for v in vectors) != count(gst[-1][i]):
            raise ValueError("Zone capacity differs from printed column total")
    headers = ["".join(s.split()) for s in forest[0][3:6]]
    seats = []
    district = None
    totals = [0, 0, 0]
    for row in forest[1:-1]:
        district = row[0] or district
        if not district or row[1] not in ("Open", "Local"):
            raise ValueError("Unbound district row")
        for i, cell in enumerate(row[3:6]):
            amount = count(cell)
            totals[i] += amount
            if amount:
                seats.append([district, row[1], i + 1, amount])
    if totals != list(map(count, forest[-1][3:6])):
        raise ValueError("SC category total mismatch")
    return dict(candidate_use=False, gst_page_28=report, gst_scenarios=gst_alternatives(*vectors),
                forest_page_15=dict(headers=headers, duplicate=len(set(headers)) < 3,
                                    totals=totals, positive_cells=seats))


if __name__ == "__main__":
    from benchmark_notifications import inventory

    files = inventory()
    print(json.dumps(reconcile(
        grid(files, "Group_II_Detailed_Notification_37_2026.pdf", 28, "Community"),
        grid(files, "FBODetailedNotification_182026.pdf", 15, "District"),
    ), indent=2))
