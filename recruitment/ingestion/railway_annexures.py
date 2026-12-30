"""Original RRB Apply Annexure B. Never substitute an FAQ or a later revision."""
import json
import re
from hashlib import sha256
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError

from recruitment.ingestion.core_evidence import read_pages
from recruitment.ingestion.http import IngestionError, SafeHTTPClient
from recruitment.ingestion.pdf import download_pdf
from recruitment.ingestion.railway_faq import HOST

# File, SHA-256, PDF pages inclusive, original close, board count, printed vacancies.
EDITIONS = {
    "03/2026": ("CEN_03_2026", "068ac32aae7bda7f72cb4aad916d4ab0148cf77e3023ed2cd958ed3a525c6f34",
                39, 39, "2026-08-14", 21, 119),
    "05/2026": ("CEN_05_2026_PM", "262799db7a35ea0da409e3dbe7c9000b1e58f4cdd53a3a0ff5c9562c54e971dd",
                31, 35, "2026-10-14", 20, 590),
    "06/2026": ("CEN_06_2026_NTPC_G", "c236d79e838026cf049824692041dd73b84621e645742fe0850f175cf9adedd0",
                31, 37, "2026-11-06", 21, 3548),
    "07/2026": ("CEN_07_2026_NTPC_UG", "503ecbf994c0b924fc3bcfb560c3e5566e8e2b067b84e676eeab3f99dc60d7fd",
                33, 40, "2026-11-13", 21, 1688),
    "08/2026": ("CEN_08_2026_StationMaster", "ca818d92ae5254950bfbb51e1c33904bd3514460765f5e234528640aa16f6ee4",
                33, 33, "2026-11-25", 21, 1265),
    "09/2026": ("CEN_09_2026_IsolatedCategory", "eae62b152929ed8b97651051055e5afd4bc8343b0f375463d23a8739406408bf",
                32, 36, "2026-12-04", 16, 191),
}
BASE = "UR SC ST OBC EWS total ExSM".split()

# Independent reconciliation of the canonical board tables, including horizontal seats.
TABLES = {
    "03/2026": "b38e9416c2d661443d0d02794d16d593376f8e4758f27a047447c0b038e0b10c",
    "05/2026": "c17110ad32851ccf5452c09b02814903b8874554f1ef7eb41c26bb10e291adaf",
    "06/2026": "5c11b05e1b2978e23944743bbc98fa1c00cb5cb43262e5a3d22ea45af13a3bad",
    "07/2026": "762c2cfdb2db9cbfc0b2459386abba8051e48d7940a296b7b0497465eca8c2fd",
    "08/2026": "444ae41fcf48dcdba4d776ff917443e8da10347ee67b64dcf7a10482ace12180",
    "09/2026": "eabbca21410d9392dc48e046822ec0eb27b4e21451daa06b376c7eee322447fb",
}


POST_TABLES = {
    "03/2026": "e72a74567f11845b1df39c96938e1dcc9e1c71b7df7fb9071f7dd9be4d748706",
    "05/2026": "33a3bdea8ac27057d63e16e3ff40aea3b244d819014ba85aa40b5f8a671d7c5c",
    "06/2026": "defe8093f8d21c58bd422af9e02d27d56348a6170b914bb7d1919ec66962eac9",
    "07/2026": "e67ac72f30262aac3abf7a53b70f177dc38d3bc0e6886ee748e84bf7335d1bb7",
    "08/2026": "52047b137455b8a0408329e4b0b4ef5ed16338f9b0e2c15cdaaa346f00492059",
    "09/2026": "a116ffdd73c6d235461f08a01abcf24a125bb3025579baf1a0b5488f9b4605a3",
}


def matches(cen, rows, tables=TABLES):
    return sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest() == tables[cen]


def url(cen):
    return f"https://{HOST}/assets/forms/{EDITIONS[cen][0]}.pdf"


def columns(cen):
    order = {"03": "LD", "05": "VI LD HI MD", "07": "VI HI LD OD MD", "08": ""}.get(
        cen[:2], "VI LD HI OD MD").split()
    return BASE + order + ([] if cen == "03/2026" else ["backlog_" + k for k in order])


def post_rows(text, cells, fields, totals):
    """Read post number and railway/production unit, carrying merged cells within a board only."""
    result = {}
    start = 0
    for end in re.finditer(r"RRB ([A-Z-]+) TOTAL " + cells, text):
        board = end[1]
        if board == "GRAND":
            continue
        part = text[start:end.start()]
        start = end.end()
        pos, post = 0, None
        units = result[board] = {}
        for row in re.finditer(r"\b(?:[2-7] )?([A-Z/.-]+) " + cells, part):
            label = part[pos:row.start()].strip()
            match = re.search(r"\b([1-9]) [A-Z][A-Z /().-]+$", label)
            if match:
                post = match[1]
            pos = row.end()
            if not post or row[1] in units.setdefault(post, {}):
                raise IngestionError("invalid_post_row")
            units[post][row[1]] = dict(zip(fields, map(int, row[2].split())))
        for key in fields:
            if sum(r[key] for p in units.values() for r in p.values()) != totals[board][key]:
                raise IngestionError("post_totals")
    return result


def extract(cen, content):
    _, expected, first, last, _, count, total = EDITIONS[cen]
    if sha256(content).hexdigest() != expected:
        raise IngestionError("changed")
    pages, _ = read_pages(content)
    text = " ".join(" ".join(pages[first-1:last]).upper().split())
    fields = columns(cen)
    cells = r"((?:\d+ ){" + str(len(fields)-1) + r"}\d+)\b"
    rows = {}
    single = {}
    if cen in ("03/2026", "08/2026"):
        # Section Controller leaves the board blank on continuation lines.
        board = None
        for name, railway, values in re.findall(r"(?:\b([A-Z-]+) )?\b(?!TOTAL )([A-Z]+) " + cells, text):
            board = name or board
            single.setdefault(board, {"1": {}})["1"][railway] = dict(zip(fields, map(int, values.split())))
            row = rows.setdefault(board, dict.fromkeys(fields, 0))
            for key, n in zip(fields, values.split()):
                row[key] += int(n)
    else:
        for name, values in re.findall(r"RRB ([A-Z-]+) TOTAL " + cells, text):
            if name == "GRAND":
                continue
            if name in rows:
                raise IngestionError("duplicate_board")
            rows[name] = dict(zip(fields, map(int, values.split())))
    if not all(rows) or len(rows) != count or sum(r["total"] for r in rows.values()) != total:
        raise IngestionError("annexure_totals")
    for name, row in rows.items():
        difference = row["total"] - sum(row[k] for k in BASE[:5])
        # CEN 05/2026 section 9.2, PDF p.13. Separately labelled backlog
        # seats have no community assignment. Regular PwBD seats overlap.
        if difference != (row["backlog_LD"] if cen == "05/2026" else 0):
            raise IngestionError("annexure_split")
    if not matches(cen, rows):
        raise IngestionError("annexure_layout")
    for board, posts in (single or post_rows(text, cells, fields, rows)).items():
        rows[board]["posts"] = posts
    if not matches(cen, rows, POST_TABLES):
        raise IngestionError("post_layout")
    return rows


def verified_roster(cen, entry):
    if cen not in EDITIONS or not isinstance(entry, dict):
        return None
    _, digest, first, last, _, _, total = EDITIONS[cen]
    rows = entry.get("boards")
    if (entry.get("url") != url(cen) or entry.get("status") != "verified_original"
            or entry.get("sha256") != digest or not matches(cen, rows, POST_TABLES)):
        return None
    units = {}
    for board, row in rows.items():
        unit = units[board] = {"vertical": {key: row[key] for key in BASE[:5]}, "total": row["total"],
                               "posts": row["posts"],
                               "horizontal": {k: v for k, v in row.items() if k not in BASE[:6] and k != "posts"}}
        if (cen, board) == ("05/2026", "RANCHI"):
            unit["separate_backlog"] = {"post": "1", "railway": "SER", "LD": 1,
                                         "reference": "CEN 05/2026 section 9.2, pp.13,34"}
        if cen == "03/2026":
            unit["horizontal"]["PwBD"] = 0
    result = {"total": total, "units": units, "pdf_pages": [first, last], "basis": "board totals across posts"}
    if cen == "03/2026":
        result["horizontal"] = {"PwBD": 0}
    return result


JE_URL = f"https://{HOST}/assets/forms/CEN_04_2026_JE.pdf"
JE_FAQ = "b31e86b7d037450194a278a98d20f7ca65d75827a7451e3a6dd2ced65da788e4"
# Published leads, not verified editions. The second amendment's filename even
# says 2024. Do not infer a date, a CEN or an allocation from a filename.
JE_DOCUMENTS = {
    "detailed": "https://www.rrbthiruvananthapuram.gov.in/assets/pdf/Detailed_CEN_04_20262.pdf",
    "correction_1": "https://rrb.indianrailways.gov.in/-/image/1787108023956Corrigendum_1_CEN_04-2026.pdf/examsDocuments",
    "correction_2": ("https://rrb.indianrailways.gov.in/-/image/1793795455502Corrigendum_2_CEN_04-2026_"
                     "(Enhancement_JE_P.Way_&_JE_Signal)_04.11.2024.pdf/examsDocuments"),
}


def je_documents(client_factory=SafeHTTPClient):
    """Watch issuer links for actual, readable documents without importing their terms."""
    results = {}
    stopped = set()
    with client_factory() as client:
        for key, link in JE_DOCUMENTS.items():
            host = urlsplit(link).hostname
            entry = results[key] = {"url": link, "status": "not_checked"}
            if host in stopped:
                continue
            try:
                data = download_pdf(client, link, allowed_hosts=(host,))
                pages, total = read_pages(data)
                text = " ".join(" ".join(pages).upper().split())
                if not pages or len(pages) != total:
                    raise IngestionError("incomplete_document")
                match = re.search(r"\bCEN(?:\s+NO)?[. :\-]*0?4\s*/\s*2026\b", text)
                je = re.search(r"\b(?:JE|JUNIOR ENGINEER)\b", text)
                if key == "detailed":
                    kind = re.search(r"ANNEXURE\s*[-–]?\s*B\b", text) and "RANCHI" in text and "EWS" in text
                else:
                    kind = re.search(r"(?:CORRIGENDUM|AMENDMENT)(?:\s+NO)?[. :\-]*0?" + key[-1] + r"\b", text)
                entry.update(sha256=sha256(data).hexdigest(), pages=total,
                             status="requires_review" if match and je and kind else "identity_unconfirmed")
            except (IngestionError, ValidationError, ValueError, RuntimeError) as exc:
                reason = getattr(exc, "code", "invalid_document")
                entry.update(status="unavailable", reason=reason)
                if reason in {"access_denied", "robots_denied", "access_control_detected",
                              "retry_later", "retry_exhausted"}:
                    stopped.add(host)
    return results


def observe_je(client_factory=SafeHTTPClient):
    """Watch the published JE link for replacement. Its known eight pages are an FAQ."""
    row = {"url": JE_URL}
    try:
        with client_factory() as client:
            content = download_pdf(client, JE_URL, allowed_hosts=(HOST,))
        digest = sha256(content).hexdigest()
        row.update(sha256=digest, status="faq_only" if digest == JE_FAQ else "replacement_requires_review")
    except (IngestionError, ValidationError, ValueError, RuntimeError) as exc:
        row.update(status="unavailable", reason=getattr(exc, "code", "invalid_document"))
    return row


def observe(client_factory=SafeHTTPClient):
    receipts = {cen: {"url": url(cen), "status": "not_checked"} for cen in EDITIONS}
    with client_factory() as client:
        for cen in EDITIONS:
            entry = receipts[cen]
            try:
                content = download_pdf(client, url(cen), allowed_hosts=(HOST,))
                entry["sha256"] = sha256(content).hexdigest()
                entry["boards"] = extract(cen, content)
                entry["status"] = "verified_original"
            except IngestionError as exc:
                entry["status"] = exc.code
                if client.blocked or exc.code in {"retry_later", "access_denied", "access_control_detected",
                                                  "retry_exhausted"}:
                    break
            except (ValidationError, ValueError, RuntimeError):
                entry["status"] = "invalid_document"
    return receipts
