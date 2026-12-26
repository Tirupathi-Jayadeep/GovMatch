"""Offline review index for SSC Phase XIV, 21 December 2026.

Run with python -B research/r16/priority/ssc_evidence.py for JSON on stdout.
The saved packets record observations, not current vacancies or eligibility.
Revalidate the joins against official captures before revising either pin.
"""

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PINS = {
    "criteria21": "391a4cf85a9c2d8b9f54c0870793dad5efdf0f04c1765a362512da4c82aac43f",
    "parent-evidence": "6752070d0b32632a8df5f90f34e29ad06d9d163baca56277e918fd1a0dbf5d69",
}


def _packet(name):
    packet = json.loads((ROOT / f"{name}.json").read_text(encoding="utf-8"))
    data = json.dumps(packet["ssc"], sort_keys=True).encode()
    if hashlib.sha256(data).hexdigest() != PINS[name]:
        raise ValueError(f"Unreviewed SSC snapshot in {name}")
    return packet


def build():
    """Return one historical review record per original or added code."""
    parent = _packet("parent-evidence")
    criteria = _packet("criteria21")["ssc"]
    if parent["receipts"]["annex"] != criteria["original"]:
        raise ValueError("Different original advertisement versions")
    return _join(parent["ssc"], criteria)


def _join(parent, criteria):
    originals = {r["code"]: r for r in parent["index"]}
    april = criteria["april"]
    additions = april["additional"]
    withdrawals = april["withdrawn"]
    cancellations = parent["cancellations"]
    details = {r["code"]: r for r in criteria["details"]}
    if (
        len(originals) != len(parent["index"])
        or originals.keys() != criteria["base_fields"].keys()
        or additions.keys() & originals.keys()
        or additions.keys() != set(criteria["extra"])
        or withdrawals.keys() != set(criteria["missing"])
        or not withdrawals.keys() <= originals.keys()
        or not cancellations.keys() <= originals.keys() - withdrawals.keys()
        or len(details) != len(criteria["details"])
        or not details.keys() <= (originals.keys() - withdrawals.keys()) | additions.keys()
    ):
        raise ValueError("Inconsistent post scope")

    records = {}
    for code, row in (originals | additions).items():
        if code in additions:
            source = april["receipts"]["additional"]
            low, high = row["age"]
            level = row["exam_level"]
        else:
            source = criteria["original"]
            page, low, high, level = criteria["base_fields"][code]
            if row["page"] != page:
                raise ValueError(f"Page mismatch for {code}")

        evidence = {
            "advertisement": dict(source, page=row["page"]),
            "directory": criteria["directory"],
        }
        status = "unverified"
        seats = row["counts"][5]
        if code in withdrawals:
            w = withdrawals[code]
            if w["parent_page"] != row["page"] or w["seats"] != seats:
                raise ValueError(f"Withdrawal mismatch for {code}")
            status = "withdrawn"
            evidence["withdrawal"] = dict(
                april["receipts"]["withdrawal"], page=w["withdrawal_page"]
            )
        elif code in cancellations:
            c = cancellations[code]
            event = c["event"]
            if (
                event["cycle"] != parent["cycle"]
                or event["code"] != code
                or event["action"] != "post cancellation"
                or c["parent"] != row
            ):
                raise ValueError(f"Cancellation mismatch for {code}")
            status = "cancelled"
            evidence["cancellation"] = c["receipt"]

        detail = details.get(code)
        conflicts = []
        if detail:
            evidence["public_page"] = criteria["public_page"]
            evidence["levels"] = criteria["levels"]
            if detail["portal_active"] and status == "cancelled":
                conflicts.append("portal_active_despite_cancellation")
            if detail["age"] != [low, high] or detail["exam_level"] != level:
                raise ValueError(f"Detail criteria mismatch for {code}")
        records[code] = {
            "cycle": parent["cycle"],
            "code": code,
            "title": row["name"],
            "department": row["department"],
            "origin": "addendum" if code in additions else "original",
            "advertised_seats": seats,
            "age_min": low,
            "age_max": high,
            "exam_level": level,
            "status": status,
            "directory_listed": code not in withdrawals,
            "detail": detail,
            "conflicts": conflicts,
            "evidence": evidence,
            "review_required": True,
        }
    return records


if __name__ == "__main__":
    print(json.dumps(build(), sort_keys=True))
