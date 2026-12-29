"""Read-only consistency checks for the last archived GovMatch daily run."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

CATEGORIES = {"UPSC", "SSC", "Railway", "Banking", "APPSC"}
EXPECTED = {"eligible": "eligible", "not_eligible": "not_eligible", "check": "check",
            "cancelled": "not_eligible", "at_close": "not_eligible"}


def disputed_cells(summaries):
    """Keep unit, claim, post and role identity even when two runs have equal counts."""
    cells = {}
    for name, row in summaries.items():
        before = len(cells)
        for role, items in row.get("unresolved_cells", {}).items():
            if not isinstance(items, list) or not items:
                raise ValueError(f"{name} invalid disputed role")
            for item in items:
                if not isinstance(item, dict) or not item.get("category"):
                    raise ValueError(f"{name} invalid disputed cell")
                key = (name, role, json.dumps(item, sort_keys=True))
                if key in cells:
                    raise ValueError(f"{name} duplicate disputed cell")
                cells[key] = {"scope": name, "role": role, "cell": item}
        if len(cells) - before != row["allocation_checks"].get("unresolved", 0):
            raise ValueError(f"{name} unresolved count mismatch")
    return cells


def compare_disputes(folder, data, current):
    stamp = data.get("compared_with")
    if not stamp:
        return {"status": "no_baseline"}
    try:
        end = datetime.fromisoformat(stamp)
        if end.tzinfo is None or end >= datetime.fromisoformat(data["finished_at"]):
            raise ValueError("Unordered comparison")
        archive = folder / (end.isoformat().replace(":", "-") + ".json")
        prior = json.loads(archive.read_bytes())
        evidence = prior["eligibility_evidence"]
        if (prior["finished_at"] != stamp or prior["dry_run"] is not False or prior.get("archive_error")
                or evidence["failures"] != [] or set(evidence["unattended"]) != CATEGORIES):
            raise ValueError("Invalid comparison")
        old = disputed_cells(evidence["unattended"])
    except (OSError, TypeError, ValueError, KeyError, AttributeError):
        return {"status": "baseline_unavailable"}
    # A role can disappear because its source was unavailable. Never infer a correction.
    return {"status": "compared", "previous": stamp, "unchanged": len(old.keys() & current.keys()),
            "new": [current[key] for key in sorted(current.keys() - old.keys())],
            "no_longer_observed": [old[key] for key in sorted(old.keys() - current.keys())]}


def issuer_status(categories):
    upsc, bank, rail = (categories[key] for key in ("UPSC", "Banking", "Railway"))
    return {
        "upsc": upsc.get("sources", {}).get("UPSC_FEED", {}),
        "upsc_rss": upsc.get("rss", {}).get("status", "not_checked"),
        "upsc_advertisements": upsc.get("advertisement_comparison", {}),
        "sbi": bank.get("sources", {}).get("SBI", {}),
        "sbi_po_documents": bank.get("sbi_po_documents", []),
        "sbi_registrations": {key: value["status"] for key, value in bank.get("sbi_registrations", {}).items()},
        "je_document": rail.get("je_document", {}).get("status", "not_checked"),
        "je_issuer_documents": {key: value["status"] for key, value in rail.get("je_issuer_documents", {}).items()},
    }


def inspect_receipt(path, *, now=None, since=None, task_start=None):
    raw = path.read_bytes()
    data = json.loads(raw)
    if task_start and data.get("manual_recovery_for"):
        raise ValueError("Manual recovery cannot verify a scheduled run")
    finished = datetime.fromisoformat(data["finished_at"])
    now = now or datetime.now(timezone.utc)
    if finished.tzinfo is None or (since is not None and since.tzinfo is None):
        raise ValueError("Expected a timestamp with timezone")
    if not now - timedelta(hours=26) <= finished <= now or (since and finished < since):
        raise ValueError("Stale or future receipt")
    started = datetime.fromisoformat(data["started_at"]) if "started_at" in data else None
    if started is None and (since or task_start):
        raise ValueError("Missing start time")
    if started and (started.tzinfo is None or started > finished or (since and started < since)):
        raise ValueError("Invalid or stale start time")
    if "preflight_started_at" in data:
        preflight = datetime.fromisoformat(data["preflight_started_at"])
        if not started or preflight.tzinfo is None or not started <= preflight <= finished:
            raise ValueError("Invalid preflight time")
    if task_start and (task_start.tzinfo is None or (since and task_start < since)
                       or not task_start <= started <= task_start + timedelta(minutes=2)):
        raise ValueError("Receipt does not match scheduler start")
    archive = path.parent / "daily-history" / (finished.isoformat().replace(":", "-") + ".json")
    if data.get("archive_error") or archive.read_bytes() != raw:
        raise ValueError("Archive differs from current receipt")
    evidence = data["eligibility_evidence"]
    if data.get("dry_run") is not False or evidence.get("failures") != []:
        raise ValueError("Dry run or failed evidence audit")
    summaries = evidence["unattended"]
    if set(summaries) != CATEGORIES or set(data["categories"]) != CATEGORIES:
        raise ValueError("Missing category or unexpected scope")
    current = disputed_cells(summaries)
    result = {}
    for name, item in summaries.items():
        counts = item["allocation_checks"]
        unresolved = item.get("unresolved_cells", {})
        previews = item["synthetic_previews"]
        if (item["controls"] != EXPECTED or counts.get("disagreement") or not counts.get("checked")
                or any(type(n) is not int or n < 0 for n in (*counts.values(), *previews.values(),
                                                             item["approved_open_posts"]))
                or set(previews) - {"eligible", "not_eligible", "check"}
                or sum(previews.values()) != 3 * item["approved_open_posts"]):
            raise ValueError(f"{name} controls, previews or allocations incomplete")
        result[name] = {"source_status": data["categories"][name]["status"], "controls": len(EXPECTED),
                        "approved_open_posts": item["approved_open_posts"], "previews": previews,
                        "allocation_checks": counts, "unresolved_cells": unresolved}
    return {"started_at": started.isoformat() if started else None,
            "preflight_started_at": data.get("preflight_started_at"),
            "network_preflight": data.get("network_preflight"),
            "database_preflight": data.get("database_preflight"),
            "idle_sleep_request_active": data.get("idle_sleep_request_active"),
            "manual_recovery_for": data.get("manual_recovery_for"),
            "dispute_comparison": compare_disputes(archive.parent, data, current),
            "issuer_status": issuer_status(data["categories"]),
            "definite_checks": sum(row["allocation_checks"]["checked"] for row in summaries.values()),
            "unresolved_count": len(current),
            "finished_at": finished.isoformat(), "archive_identical": True, "verification_complete": True,
            "daily_run_failed": data["failed"], "categories": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, default=Path(__file__).resolve().parents[1]/"logs"/"daily-status.json")
    parser.add_argument("--since", type=datetime.fromisoformat, help="Earliest allowed start with UTC offset")
    parser.add_argument("--task-start", type=datetime.fromisoformat, help="Scheduler LastRunTime with UTC offset")
    args = parser.parse_args()
    try:
        result = inspect_receipt(args.receipt, since=args.since, task_start=args.task_start)
    except (ValueError, TypeError, KeyError, OSError, AttributeError) as error:
        parser.error(f"Could not verify receipt ({error})")
    print(json.dumps(result, indent=2))
    changes = result["dispute_comparison"]
    review = changes["status"] == "baseline_unavailable" or changes.get("new") or changes.get("no_longer_observed")
    return int(bool(result["daily_run_failed"] or review or any(
        row["source_status"] != "success" for row in result["categories"].values()
    )))


if __name__ == "__main__":
    raise SystemExit(main())
