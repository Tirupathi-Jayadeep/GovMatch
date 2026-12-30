"""Edition-specific original vacancy counts. Overlapping seats never increase totals."""
import re

from recruitment.ingestion import (
    appsc_december, appsc_editions, core_evidence, ibps_prior, ibps_tables, ibps_xvi, ssc_departmental, upsc_gazette,
)
from recruitment.ingestion.http import IngestionError


def require(condition):
    if not condition:
        raise IngestionError("roster_mismatch")


def allocation(total, vertical, **extra):
    require(sum(vertical.values()) == total and min(vertical.values()) >= 0)
    return {"total": total, "vertical": vertical, **extra}


def bank_row(values):
    sc, st, obc, ews, ur, total, *other = values
    return allocation(total, dict(SC=sc, ST=st, OBC=obc, EWS=ews, UR=ur),
                      horizontal=dict(zip(("HI", "OC", "VI", "ID", "ESM", "DESM"), other)))


def numbers(row):
    return [int(n) for n in row.split()]


def bank_totals(pages, index, digest):
    historical = ibps_prior.EDITIONS.get(digest)
    if digest == ibps_tables.RURAL or historical == "RRBs XIV":
        page = (40 if historical else 45) + index
        text = pages[page-1]
        if page == 41 and digest == "b8da28e01e2e43704eea9e68cf6287b0c46e2a83857061fa314c5f8accb3eccb":
            # Two ST cells wrap mid-number in this edition, confirmed by the other XIV table.
            text = text.replace("BANK 81 10 7 81 54 215 538", "BANK 81 107 81 54 215 538")
            text = text.replace("BANK 293 22 4 345 172 691 1725", "BANK 293 224 345 172 691 1725")
        width = 12 if index == 1 else 10
        matches = re.findall(r"(\d{1,2}) ([A-Z][A-Z &.\-]+?) ((?:(?:\d+|NR) ){" +
                             str(width-1) + r"}(?:\d+|NR))\b", text)
        require([int(i) for i, _, _ in matches] == list(range(1, 29)))
        rows = {}
        for _, label, raw in matches:
            require(label not in rows)
            rows[label] = None if "NR" in raw else bank_row(numbers(raw))
        return {"page": page, "units": rows, "basis": "reporting banks only"}
    if digest == ibps_xvi.CLERK or historical == "CSA XV":
        first = 38 if historical else 39
        text = " ".join(pages[first-1:51])
        units = re.findall(r"(?:STATE|UT)\s*:\s*(.+?) BANKS", text)
        totals = re.findall(r"\bTOTAL ((?:\d+ ){11}\d+)\b", text)
        require(len(set(units)) == len(units) == len(totals) == (36 if historical else 37))
        return {"pages": [first, 51], "basis": "reported state and UT totals",
                "units": {u: bank_row(numbers(v)) for u, v in zip(units, totals)}}
    if digest == ibps_xvi.OFFICER or historical == "PO/MT XV":
        page, slot = (35 if historical else 36), 0
        expected = 1
    else:
        page, slot = ((40, 0), (39, 0), (41, 1), (40, 1), (39, 1), (41, 0))[index-1]
        if historical:
            page -= 5
        expected = 2
    rows = re.findall(r"\bTOTAL ((?:\d+ ){9}\d+)\b", pages[page-1])
    require(len(rows) == expected)
    return {**bank_row(numbers(rows[slot])), "page": page, "basis": "reported banks only"}


def indexed(key):
    # Original indexed advertisements only. Later registration dates do not amend seats.
    if key == "CRPD/PO/2026-27/09":
        return allocation(1500, dict(SC=234, ST=144, OBC=390, EWS=144, UR=588),
                          included_backlog={"SC": 18, "ST": 36},
                          horizontal={"PwBD": 61}, pwbd_breakdown={"VI": 15, "HI": 16, "LD": 14, "d&e": 16},
                          included_horizontal_backlog={"HI": 1, "d&e": 2})
    if key == "UPSC/15/2026/26121501212":
        return allocation(8, {"UR": 4, "EWS": 1, "OBC": 2, "SC": 1}, horizontal={"PwBD": 1}, page=1)
    if key.startswith("UPSC/16/2026/"):
        if key.endswith("/26121601426"):
            return allocation(3, {"UR": 3}, horizontal={"PwBD": 1}, page=1)
        if key.endswith("/26121602126"):
            return allocation(14, {"UR": 9, "EWS": 2, "SC": 3}, horizontal={"PwBD": 0}, page=3)
    if key.startswith("CRPD/SCO/2026-27/"):
        role = key.removeprefix("CRPD/SCO/2026-27/")
        if role in {"28/security-manager", "28/security-deputy"}:
            return allocation(60, dict(SC=9, ST=4, OBC=16, EWS=6, UR=25),
                              shared_pool="CRPD/SCO/2026-27/28",
                              roster_source="https://sbi.bank.in/documents/77530/57941334/03112026_1_ADV_Security%2BOfficer.pdf/69e017fe-5e1c-6312-c285-8855f9882102?download=true&t=1793713497818&version=1.0")
        if role == "29/fire":
            return allocation(17, dict(SC=2, ST=2, OBC=1, EWS=1, UR=11), included_backlog={"ST": 1},
                              roster_source="https://sbi.bank.in/documents/77530/57941334/04112026_FINAL%2BDRAFT%2BADVERTISEMENT%2BCRPD-SCO_29_ENGINEER.pdf/4d1be5a0-727d-61b5-1ea4-85570f437345?t=1793788834905")
        if role == "31/data-chief":
            return allocation(2, dict(UR=2), horizontal={"VI": 1})
        if role == "31/data-manager":
            return allocation(14, dict(SC=2, ST=1, OBC=1, EWS=1, UR=9))
        if role == "31/data-deputy":
            return allocation(4, dict(SC=1, OBC=1, UR=2), included_backlog={"SC": 1, "OBC": 1})
        if role == "32":
            return allocation(21, dict(SC=3, ST=1, OBC=5, EWS=2, UR=10), horizontal={"VI": 1})
    if key == "CRPD/CR/2026-27/17":
        return allocation(7680, dict(SC=1114, ST=837, OBC=1716, EWS=760, UR=3253),
                          basis="national regular seats only, verify state and backlog separately")
    if key == "CEN-03/2026":
        return {"horizontal": {"PwBD": 0}, "page": 1}
    if key == "CEN-06/2026":
        return {"total": 3548, "by_role": {"Goods Train Manager": 2750, "Senior Clerk": 371,
                "Junior Accounts Assistant": 300, "Chief Commercial Cum Ticket Supervisor": 127}}
    if key == "CEN-08/2026":
        return {"total": 1265}
    return None


AP_COLUMNS = "OC EWS BC-A BC-B BC-C BC-D BC-E SC-I SC-II SC-III ST".split()
ZONES = ("I", "II", "III", "IV", "V", "VI")


def ap_cells(row):
    return [0 if token.startswith("-") else int(token) for token in row.split()]


def ap_line(values, page):
    require(len(values) == 12)
    return allocation(values[-1], dict(zip(AP_COLUMNS, values)), page=page)


def zonal(text, page, zones):
    """Each category has one Open/Local pair per zone. Ignore later horizontal rows."""
    text = text.upper().split(" LOCAL OC ", 1)[-1]
    text = "OC " + text.split(" TOTAL ", 1)[0]
    text = re.sub(r"SC[ (]*-? *GR-(I+)\)?", r"SC-\1", text)
    text = re.sub(r" *\(\d* *CF\)| *CF", "", text)
    rows = re.findall(r"\b(OC|SC-I{1,3}|BC-[A-E]|ST|EWS) ((?:(?:\d+|--?)(?: |$))+)", text)
    require(len(rows) >= 5 and len(dict(rows)) == len(rows))
    units = {z: {"open": {}, "local": {}} for z in zones}
    for name, raw in rows:
        cells = ap_cells(raw)
        if page == 13 and name == "BC-B" and len(cells) == 14 and len(zones) == 6:
            # AMVI visual table has an empty Zone V local cell before Zone VI.
            cells.insert(9, 0)
        require(len(cells) in (len(zones)*2, len(zones)*2+3))
        for i, zone in enumerate(zones):
            units[zone]["open"][name], units[zone]["local"][name] = cells[i*2:i*2+2]
    return ap_units(units, page)


def ap_units(units, page):
    totals = {}
    for pair in units.values():
        for row in pair.values():
            for key, n in row.items():
                totals[key] = totals.get(key, 0) + n
    return allocation(sum(totals.values()), totals, page=page, zone_rows=units)


def lecturer(code, pages):
    if 8 <= code <= 17:
        match = re.search(rf"\b{code:02} Lecturer in SCERT, [^\d]+ ((?:[\d-]+ ){{11}}\d+)", pages[25])
        require(match)
        return ap_line(ap_cells(match[1]), 26)
    page = 23 if code < 5 else 24 if code < 8 else 27 + (code-18)//2
    text = pages[page-1].partition(f"{code:02}: ")[2].partition(f"{code+1:02}: ")[0]
    pairs = re.findall(r"\b(M?Z-I{1,3}|Z-IV|Z-VI?) OPEN ((?:[\d-]+ ){12})[\d-]+ LOCAL "
                       r"((?:[\d-]+ ){11}[\d-]+)", text)
    require(len(pairs) == len({p[0] for p in pairs}) == (2 if code < 8 else 6))
    units = {}
    for zone, opened, local in pairs:
        units[zone] = {key: ap_line(ap_cells(row), page)["vertical"]
                       for key, row in (("open", opened), ("local", local))}
    return ap_units(units, page)


def gst_disputes(units):
    """Page 28. Keep availability only if both readings agree, never repair seat counts."""
    # Every column total balances. Fix those totals and all undisputed categories.
    # Compare the printed cells with every distribution satisfying the printed
    # OC and SC-II subtotals. Only two SC-II seats exist across all six zones.
    conflicts = {z: {} for z in ZONES}
    for kind, totals, oc_total, sc_total in (
        ("open", (1, 1, 1, 0, 1, 1), 5, 0),
        ("local", (11, 4, 10, 0, 6, 4), 16, 2),
    ):
        rows = [units[z][kind] for z in ZONES]
        require(tuple(sum(row.values()) for row in rows) == totals)
        capacity = [row["OC"] + row["SC-II"] for row in rows]
        require(sum(capacity) == oc_total + sc_total)
        for zone, row, slots in zip(ZONES, rows, capacity):
            conflicts[zone][kind] = []
            for key, limit, other in (("OC", oc_total, sc_total), ("SC-II", sc_total, oc_total)):
                low, high = max(0, slots - other), min(slots, limit)
                if (low > 0) != (high > 0) or (row[key] > 0) != (low > 0):
                    conflicts[zone][kind].append(key)
    return conflicts


def group(code, pages):
    if code == 6:
        # Page 28 omits two empty cells from the SC-II text layer.
        raw = "SC Gr-II - - - - 01 - - 01 - - - 02 02"
        require(pages[27].count(raw) == 1)
        result = zonal(pages[27].replace(raw, "SC Gr-II - - - - 01 - - - - 01 - - - 02 02"), 28, ZONES)
        require(result["vertical"] == dict(zip(AP_COLUMNS, (21, 2, 5, 3, 0, 1, 0, 2, 2, 2, 2))))
        # Printed OC and SC-II open/local totals differ from their cells by one.
        require("OC 01 06 01 02 - 04 - - 01 03 01 02 05 16 21" in pages[27])
        subtotals = {}
        for name, printed in (("OC", [5, 16]), ("SC-II", [0, 2])):
            observed = [sum(pair[kind][name] for pair in result["zone_rows"].values())
                        for kind in ("open", "local")]
            subtotals[name] = {"printed_open_local": printed, "summed_open_local": observed}
        result.update(reconciliation={"page": 28, "source": "APPSC 37/2026 post 06",
                                      "subtotals": subtotals},
                      warning="OC and SC-II open/local subtotals conflict",
                      disputed_by_zone=gst_disputes(result["zone_rows"]))
        return result
    if code == 16:
        # The printed BC-A cell is empty. The only seat is OC.
        return allocation(1, {"OC": 1}, page=39)
    if code <= 7:
        page = (20, 21, 23, 25, 27, 28, 30)[code-1]
        return zonal(pages[page-1], page, ("I", "III", "IV", "V", "VI") if code == 1 else ZONES)
    if code == 12:
        return allocation(1, {"OC": 1}, page=35, district="Visakhapatnam")
    if code == 13:
        return ap_line([19, 6, 1, 2, 0, 7, 2, 1, 1, 6, 2, 47], 37)
    if code <= 11:
        page = (32, 33, 33, 34)[code-8]
        text = pages[page-1].split("I II III ")[2 if code == 10 else 1].partition(" NOTE")[0]
        row = re.sub(r" \(\d+ CF\)|CF", "", text)
    else:
        page = 39 if code <= 24 else 40
        text = pages[page-1].partition(f"{code}. Junior Office Assistant")[2].partition("Service ")[2]
        row = text.replace(" CF", "")
    return ap_line(ap_cells(" ".join(row.split()[:12])), page)


def forest_districts(text):
    require("SC- Group(I) SC- Group(II) SC- Group(I)" in text)
    # Both outer SC columns are labelled I. Keep them combined even when one is empty.
    # Prakasam local has one omitted dash before BC-D in the text layer.
    short = "Local - - - - - - 01 - - - 01 Nellore"
    require(text.count(short) == 1)
    text = text.replace(short, "Local - - - - - - - 01 - - - 01 Nellore")
    units = {}
    for district in ("ASR(Agency)", "Anakapalli", "Eluru (Agency)", "Prakasam", "Nellore",
                     "Nandyal", "Tirupati", "Annamayya", "Y.S.R. Kadapa", "Chittoor"):
        match = re.search(re.escape(district) + r" Open ((?:[\d-]+ ){12})(\d+) Local ((?:[\d-]+ ){12})", text)
        require(match)
        pair = units[district.upper()] = {}
        for kind, raw in (("open", match[1]), ("local", match[3])):
            values = ap_cells(raw)
            require(len(values) == 12 and sum(values[:-1]) == values[-1])
            require(values[2:4] == [0, 0])
            pair[kind] = dict(zip("OC SC BC-A BC-B BC-C BC-D BC-E ST EWS".split(),
                                  [values[0], sum(values[1:4]), *values[4:-1]]))
        require(sum(sum(r.values()) for r in pair.values()) == int(match[2]))
    result = ap_units(units, 15)
    require(list(result["vertical"].values()) == [7, 4, 3, 0, 1, 2, 1, 5, 0])
    result.update(reconciliation={"page": 15, "source": "APPSC 18/2026 Forest Beat Officer",
                                  "printed_sc_headers": ["I", "II", "I"],
                                  "column_totals": [4, 0, 0]},
                  warning="Repeated SC heading. Subgroup unresolved.", unit_type="district",
                  women_included={"ASR(AGENCY)": {"ST": 1}, "Y.S.R. KADAPA": {"BC-E": 1}})
    return result


def ap_roster(digest, index, post, pages):
    number = appsc_editions.EDITIONS.get(digest)
    if digest == appsc_december.LECTURERS:
        result = lecturer(index, pages)
    elif digest == core_evidence.GROUP:
        result = group(index, pages)
    elif digest == appsc_december.ENDOWMENTS:
        result = allocation(6, {"OC": 4, "EWS": 1, "BC-B": 1}, page=11)
    elif number == 38:
        return allocation(8, {"OC": 4, "BC-A": 1, "BC-B": 1, "SC-II": 1, "ST": 1},
                          page=12, shared_pool="APPSC 38/2026", included_backlog={"BC-A": 1})
    elif number == 27:
        page = (17, 18, 20, 21, 23, 24, 25, 26)[index-1]
        zones = {1: ("I", "IV", "CZ-I", "CZ-II"), 6: ("CZ-I", "CZ-II", "CZ-III")}.get(index, ZONES)
        result = zonal(pages[page-1], page, zones)
    elif number in (12, 13, 15, 16, 24, 32, 33, 35, 36):
        page = {12: 13, 13: 14, 15: 13, 16: 14, 24: 13, 32: 12, 33: 12, 35: 13, 36: 13}[number]
        zones = {12: ("CZ-I", "CZ-II"), 33: ("CZ-I", "CZ-II"), 35: ("I", "IV", "V", "VI")}
        result = zonal(pages[page-1], page, zones.get(number, ZONES))
    elif number in (31, 34):
        result = allocation(1, {"OC": 1}, page=11 if number == 31 else 12,
                            basis="statewide" if number == 31 else "Zone VI local")
    elif number == 18:
        result = forest_districts(pages[14])
    elif number in (17, 23):
        labels = "OC SC-I SC-II SC-III BC-A BC-B BC-D ".split()
        seats = [12, 4, 3, 2, 1, 1, 2] if number == 17 else [53, 10, 9, 1, 13, 5, 1]
        if number == 23:
            labels.append("ST")
            seats.append(6)
        result = allocation(post.vacancies, dict(zip(labels + ["EWS"], seats + [1 if number == 17 else 6])), page=14)
    else:
        return None
    require(result["total"] == post.vacancies)
    return result


def screen(roster, facts, category):
    """Original seat availability only, never a merit, selection or rejection rule."""
    checks = {}
    if not roster:
        return {"original roster unavailable": None}
    if roster.get("shared_pool"):
        checks["individual allocation within shared pool"] = None
    if roster.get("warning"):
        checks["resolve printed roster ambiguity"] = None
    if "units" in roster:
        unit = roster["units"].get(facts.roster_unit)
        if not unit:
            if category == "Railway":
                if facts.claim_pwbd and roster.get("horizontal", {}).get("PwBD") == 0:
                    checks["original PwBD allocation"] = False
                return {**checks, "select a railway board": None}
            return {"select a reporting bank or state from the original roster": None}
        if category == "Railway" and (facts.railway_post or facts.railway_unit):
            rows = unit["posts"].get(str(facts.railway_post), {})
            row = rows.get(facts.railway_unit)
            if row is None:
                return {"select a listed post and railway unit": None}
            vertical = {k: row[k] for k in ("UR", "SC", "ST", "OBC", "EWS")}
            separate = unit.get("separate_backlog", {})
            extra = 0
            if separate and (str(facts.railway_post), facts.railway_unit) == (
                separate["post"], separate["railway"]
            ):
                extra = row["backlog_LD"]
                if extra != separate["LD"]:
                    return {"resolve printed SER nursing allocation": None}
            unit = {"vertical": vertical, "vertical_conflict": sum(vertical.values()) + extra != row["total"]}
            if "LD" in row:
                unit["horizontal"] = {"PwBD": extra + sum(row.get(k, 0) for k in ("VI", "HI", "LD", "OD", "MD"))}
        if unit.get("vertical_conflict"):
            return {"resolve printed SER nursing allocation": None}
        roster = unit
    seats = roster.get("vertical")
    if "zone_rows" in roster:
        unit = roster["zone_rows"].get(facts.roster_unit)
        if not unit or facts.local_claim is None:
            if roster.get("unit_type") == "district":
                return {**checks, "select district and open or local row": None}
            return {**checks, "select zone and open or local row": None}
        seats = unit["local" if facts.local_claim else "open"]
        if facts.local_claim:
            checks["local certificate for selected zone"] = facts.local_certificate
    if facts.claim_pwbd:
        count = roster.get("horizontal", {}).get("PwBD")
        checks["original PwBD allocation"] = None if count is None else count > 0
    if seats is not None:
        disputed = roster.get("disputed", ())
        if "disputed_by_zone" in roster:
            disputed = roster["disputed_by_zone"][facts.roster_unit]["local" if facts.local_claim else "open"]
        key = "OC" if category == "APPSC" else "UR"
        checks["open competition seats reported"] = None if key in disputed else seats.get(key, 0) > 0
        claim = facts.category
        if claim and claim != "UR":
            if category == "APPSC" and claim in ("SC", "BC"):
                # A printed aggregate of zero excludes every subgroup. A positive
                # aggregate under repeated headings cannot identify a subgroup.
                if roster.get("unit_type") == "district" and seats.get(claim) == 0:
                    return {**checks, "claimed vertical category seats reported": False}
                if not facts.ap_subgroup or not facts.ap_subgroup.startswith(claim + "-") or claim in seats:
                    return {**checks, "specific community subgroup": None}
                claim = facts.ap_subgroup
            checks["claimed vertical category seats reported"] = None if claim in disputed else seats.get(claim, 0) > 0
    return checks


def stored(digest, index, post, pages):
    if digest in ibps_tables.ORIGINALS or digest in ibps_xvi.ORIGINALS or digest in ibps_prior.EDITIONS:
        return bank_totals(pages, index, digest)
    if digest == ssc_departmental.DIGEST:
        cadre = post.post_name.split()[0]
        ur, sc, st, pwbd = {"CSSS": (210, 61, 16, 11), "IFS": (5, 2, 1, 0), "AFHQ": (7, 4, 3, 0),
                            "RBSS": (7, 1, 0, 0), "ECI": (1, 0, 0, 0), "CVC": (1, 1, 0, 0)}[cadre]
        require(f"{ur:02} {sc:02} {st:02} {post.vacancies:02} {pwbd:02}" in pages[1])
        result = allocation(post.vacancies, dict(UR=ur, SC=sc, ST=st), page=2, horizontal={"PwBD": pwbd})
        if cadre == "CSSS":
            result["pwbd_breakdown"] = dict(VH=2, HH=3, OH=3, other=3)
        return result
    if digest == upsc_gazette.NDA:
        male, female = ((198, 10), (37, 5), (90, 2), (16, 2), (8, 2), (21, 3))[index-1]
        require(male + female == post.vacancies)
        return {"page": 41, "total": post.vacancies, "separate_entries": dict(male=male, female=female)}
    if digest == upsc_gazette.CDS:
        result = {"page": 41, "total": post.vacancies}
        if index <= 3:
            result["included_ncc_c"] = {("Army", "Naval", "Air")[index-1]: (13, 6, 3)[index-1]}
        return result
    if digest == upsc_gazette.CBI:
        return allocation(14, dict(UR=12, SC=1, ST=1), basis="indexed commission notice",
                          roster_source="https://upsc.gov.in/uploads/2026/11/Notif-CBI-DSP-LDCE-2027-Engl-161226.pdf")
    if digest in appsc_editions.EDITIONS or digest in appsc_december.ORIGINALS or digest == core_evidence.GROUP:
        return ap_roster(digest, index, post, pages)
    return None
