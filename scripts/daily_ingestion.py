"""Windowless local scheduler entry point. Stage only, never publish or deliver."""

import os
from contextlib import contextmanager
from pathlib import Path
import sys
from io import StringIO
from datetime import datetime, timedelta, timezone
import json
import time


def observe_ssc(full):
    """Allow one delayed retry of a transient transport failure only."""
    from django.core.management import call_command
    from django.core.management.base import CommandError

    for attempt in (1, 2):
        watch = StringIO()
        try:
            call_command("monitor_ssc", full=full, stdout=watch, stderr=StringIO())
        except CommandError:
            try:
                reason = json.loads(watch.getvalue()).get("reason", "incomplete")
            except (ValueError, AttributeError):
                reason = "incomplete"
            if attempt == 1 and reason in {"network_failed", "dns_failed"}:
                initial_reason = reason
                time.sleep(60)
                continue
            return {"status": "failed", "reason": reason, "attempts": attempt}
        try:
            result = json.loads(watch.getvalue())
            if isinstance(result, dict) and result.get("status") == "success":
                result["attempts"] = attempt
                if attempt == 2:
                    result["recovered_from"] = initial_reason
                return result
        except ValueError:
            pass
        return {"status": "failed", "reason": "invalid_report", "attempts": attempt}


def full_scan_due(path, now):
    """Catch up after missed desktop runs without assuming a fixed weekday."""
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))["summary"]
        elapsed = now - datetime.fromisoformat(summary["checked_at"])
        return (summary["status"] != "success" or not summary.get("full")
                or summary["rows"] != summary["total"]
                or not timedelta(0) <= elapsed < timedelta(days=7))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return True


def category_receipts(rows, scans):
    """Account for missing adapters and failed SSC reconciliation independently."""
    from recruitment.core import REGISTRY

    receipts = {}
    for code, authority in REGISTRY.items():
        matches = [r for r in rows if r.get("source") == code]
        row = matches[0] if len(matches) == 1 else {}
        category = receipts.setdefault(authority.category, {"sources": {}})
        category["sources"][code] = {
            "status": row.get("status", "missing" if not matches else "ambiguous"),
            "discovered": row.get("discovered", 0),
            "created": row.get("created", 0),
            "errors": row.get("error_codes", []),
        }
    for key, summary in receipts.items():
        states = [row["status"] for row in summary["sources"].values()]
        if key == "SSC":
            states.append(scans.get("ssc_watch", {}).get("status", "missing"))
            if "ssc_full" in scans:
                states.append(scans["ssc_full"].get("status", "missing"))
        summary["status"] = ("success" if all(s == "success" for s in states) else
                             "partial" if any(s in ("success", "partial") for s in states)
                             else "incomplete")
    return receipts


def listing_changes(previous, current):
    """Compare positive listing evidence only. Missing links do not prove withdrawal."""
    prior = {row["source"]: row.get("listing_window", {}) for row in previous.get("sources", [])}
    changes = {}
    for row in current["sources"]:
        code = row["source"]
        before = prior.get(code, {})
        after = row.get("listing_window", {})
        if not before.get("pages") or not after.get("pages"):
            continue
        added = sorted(after.get("links", {}).keys() - before.get("links", {}).keys())
        dates = {}
        for name, exam in after.get("exams", {}).items():
            old = before.get("exams", {}).get(name, {})
            if not old.get("official_page") or old["official_page"] != exam.get("official_page"):
                continue
            left = old.get("confirmed_listing_deadline_ist")
            right = exam.get("confirmed_listing_deadline_ist")
            if left and right and left != right:
                dates[name] = {"before": left, "after": right}
        changes[code] = {"new_document_links": added, "changed_deadlines_ist": dates}
        updated = {}
        for key, ad in after.get("advertisements", {}).items():
            old = before.get("advertisements", {}).get(key)
            if old and old != ad:
                updated[key] = {"before": old, "after": ad}
        if updated:
            changes[code]["changed_advertisements"] = updated
        if code == "IBPS_CRP" and "sbi_listings" in before:
            discovered = {k: v for k, v in after.get("sbi_listings", {}).items()
                          if v != before["sbi_listings"].get(k)}
            if discovered:
                changes.setdefault("SBI", {})["new_or_changed_ibps_listings"] = discovered

    def evidence(receipt, category, key):
        return receipt.get("categories", {}).get(category, {}).get(key, {})

    before_feed, after_feed = (evidence(r, "UPSC", "rss") for r in (previous, current))
    if all(f.get("status") == "listing_only" and f.get("url") == "https://cms.upsc.gov.in/rss-feed/"
           for f in (before_feed, after_feed)):
        old_links = before_feed["advertisements"]
        updates = {name: url for name, url in after_feed["advertisements"].items() if old_links.get(name) != url}
        if updates:
            changes.setdefault("UPSC_FEED", {})["new_or_replaced_rss_links"] = updates

    # Compare only the same public URL. A failed read provides no replacement evidence.
    for category, kind, code, field, statuses in (
        ("Railway", "annexures", "RRB_CEN", "sha256", ("verified_original", "changed")),
        ("Banking", "sbi_registrations", "SBI", "closing", ("registration_only",)),
    ):
        old = evidence(previous, category, kind)
        updates = {}
        for key, entry in evidence(current, category, kind).items():
            prior = old.get(key, {})
            if (not entry.get("url") or entry["url"] != prior.get("url")
                    or entry.get("status") not in statuses or prior.get("status") not in statuses):
                continue
            left, right = prior.get(field), entry.get(field)
            if left and right and left != right:
                updates[key] = {"before": left, "after": right}
        if updates:
            changes.setdefault(code, {})["changed_" + kind] = updates
    return changes


@contextmanager
def prevent_idle_sleep(enabled, setter=None):
    """Only the job's thread requests system availability. Never keep the display awake."""
    if not enabled:
        yield False
        return
    if setter is None:
        from ctypes import windll
        setter = windll.kernel32.SetThreadExecutionState
    continuous, system_required = 0x80000000, 0x00000001
    active = bool(setter(continuous | system_required))
    try:
        yield active
    finally:
        if active:
            setter(continuous)


def observe_supplement(category, key, fetch):
    """Retry a group once only if the whole observation failed at the transport layer."""
    result = fetch()
    if isinstance(result, list):
        rows = result
    elif "status" in result:
        rows = [result]
    else:
        rows = list(result.values())
    if rows and all(row.get("status") == "unavailable" and row.get("reason") in
                    {"dns_failed", "network_failed"} for row in rows):
        category.setdefault("supplement_first_attempt", {})[key] = result
        time.sleep(60)
        result = fetch()
    category[key] = result


def check_je(railway):
    """Watch for new documents without treating an FAQ or unreviewed bytes as allocations."""
    from recruitment.ingestion.railway_annexures import EDITIONS, je_documents, observe_je

    observe_supplement(railway, "je_issuer_documents", je_documents)
    review = any(item["status"] in {"requires_review", "identity_unconfirmed"}
                 for item in railway["je_issuer_documents"].values())
    # A content change on another schedule does not block the FAQ check.
    # Stop on incomplete requests or policy denials for the shared host.
    safe = {"verified_original", "changed", "invalid_document"}
    if all(railway["annexures"].get(cen, {}).get("status") in safe for cen in EDITIONS):
        observe_supplement(railway, "je_document", observe_je)
        review |= railway["je_document"]["status"] == "replacement_requires_review"
    if review:
        railway["je_review_required"] = True
    return review or railway.get("je_document", {}).get("status") != "faq_only"


def main(*, recovery_for=None, launched=None):
    launched = launched or datetime.now(timezone.utc)
    root = Path(__file__).resolve().parent.parent
    os.chdir(root)
    sys.path.insert(0, str(root))
    from dotenv import load_dotenv

    load_dotenv(root / ".env")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    from django.conf import settings

    django.setup()
    if not settings.DB_IS_LOCAL or settings.ENVIRONMENT != "development":
        raise RuntimeError("Scheduled development ingestion requires local development settings.")
    enabled = os.name == "nt" and os.environ.get("GOVMATCH_DAILY_PREVENT_IDLE_SLEEP") == "1"
    with prevent_idle_sleep(enabled) as active:
        return run_daily(settings, root, recovery_for, active, launched)


def run_daily(settings, root, recovery_for, active, launched):
    from scripts.daily_sources import comparison_snapshot, daily_sources, wait_for_network

    started = datetime.now(timezone.utc)
    startup = "not_configured"
    if os.name == "nt" and os.environ.get("GOVMATCH_DAILY_LOCAL_PG17") == "1":
        from scripts.daily_database import ensure_local_server

        startup = ensure_local_server(settings.DATABASES["default"], root / "postgres-phase5.log")
    network = wait_for_network(settings.INGESTION_ENABLED_SOURCES) if os.name == "nt" else "not_configured"
    data = daily_sources()
    data["network_preflight"] = network
    data["database_preflight"] = startup
    data["idle_sleep_request_active"] = active
    data["started_at"] = launched.isoformat()
    data["preflight_started_at"] = started.isoformat()
    if recovery_for:
        data["manual_recovery_for"] = recovery_for.isoformat()
    failed = bool(data.get("error")) or any(
        r["status"] not in {"success", "disabled"} for r in data["sources"]
    )
    if not any(row["status"] != "disabled" for row in data["sources"]):
        failed = True
    full_path = settings.INGESTION_LOG_PATH.with_name("ssc-full.json")
    watch = any(row["source"] in {"SSC_BOARD", "SSC"} and row["status"] != "disabled"
                for row in data["sources"])
    scans = {"ssc_watch": False} if watch else {}
    if watch and full_scan_due(full_path, datetime.now(timezone.utc)):
        scans["ssc_full"] = True
    for key, full in scans.items():
        data[key] = observe_ssc(full)
        failed |= data[key]["status"] != "success"
        if data[key].get("status") != "success":
            # Do not start a larger reconciliation when the recent window failed.
            break
    if settings.RECRUITMENT_SCOPE == "core":
        data["categories"] = category_receipts(data["sources"], data)
        upsc = data["categories"]["UPSC"]
        if upsc["sources"]["UPSC_FEED"]["status"] in {"failed", "blocked", "partial"}:
            from recruitment.ingestion.upsc_rss import observe as observe_upsc, reconcile

            observe_supplement(upsc, "rss", observe_upsc)
            upsc["advertisement_comparison"] = reconcile(data["sources"], upsc["rss"])
            failed |= bool(upsc["advertisement_comparison"]["conflicts"])
        railway = data["categories"]["Railway"]
        from recruitment.ingestion.railway_annexures import (
            EDITIONS, observe as observe_annexures,
        )

        railway["annexures"] = observe_annexures()
        failed |= check_je(railway)
        failed |= any(railway["annexures"].get(cen, {}).get("status") != "verified_original" for cen in EDITIONS)
        if railway["sources"]["RRB_CEN"]["status"] in {"failed", "blocked", "partial"}:
            from recruitment.ingestion.railway_faq import observe

            railway["supporting_faqs"] = observe()
        banking = data["categories"]["Banking"]
        sbi = banking["sources"]["SBI"]
        if sbi["status"] == "failed" and set(sbi["errors"]) == {"http_not_found"}:
            from recruitment.ingestion.sbi_registration import observe_po

            observe_supplement(banking, "sbi_po_documents", observe_po)
            if any(doc["status"] in {"requires_review", "identity_unconfirmed"}
                   for doc in banking["sbi_po_documents"]):
                banking["sbi_po_review_required"] = True
        leads = next((r.get("listing_window", {}).get("sbi_listings", {}) for r in data["sources"]
                      if r["source"] == "IBPS_CRP" and r["status"] in {"success", "partial"}), {})
        if leads or banking["sources"]["SBI"]["status"] in {"failed", "blocked", "partial"}:
            from recruitment.ingestion.sbi_registration import observe as observe_sbi

            observe_supplement(banking, "sbi_registrations", lambda: observe_sbi(listings=leads))
            confirmed = {row["url"].split("/")[3] for row in banking["sbi_registrations"].values()
                         if row.get("listing") and row["status"] == "registration_only"}
            banking["sbi_discovery"] = {"listed": sorted(leads), "matched": sorted(confirmed),
                                        "unverified": sorted(leads.keys() - confirmed)}
            failed |= bool(leads.keys() - confirmed)
        from eligibility.core_audit import audit, receipt_categories
        from eligibility.unattended import verify

        try:
            report = audit(receipt_categories(data), details=True)
            verify(report)
            report.pop("roles")
            data["eligibility_evidence"] = report
            failed |= bool(report["failures"])
        except Exception:
            # Keep completed source receipts even if evidence verification failed.
            data["eligibility_evidence"] = {"error": "verification_incomplete"}
            failed = True
        failed |= any(c["status"] != "success" for c in data["categories"].values())
    data.update(finished_at=datetime.now(timezone.utc).isoformat(), failed=failed)
    path = settings.INGESTION_LOG_PATH.with_name("daily-status.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    if "categories" in data:
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            prior = previous.get("comparison_snapshot", previous)
            data["listing_changes"] = listing_changes(prior, data)
            data["comparison_snapshot"] = comparison_snapshot(previous, data)
            data["compared_with"] = previous.get("finished_at")
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            data["compared_with"] = None
            data["comparison_snapshot"] = comparison_snapshot({}, data)
        history = path.parent / "daily-history"
        try:
            history.mkdir(exist_ok=True)
            receipt = history / (data["finished_at"].replace(":", "-") + ".json")
            with receipt.open("x", encoding="utf-8") as output_file:
                json.dump(data, output_file, indent=2)
        except OSError:
            data.update(failed=True, archive_error=True)
            failed = True
    temporary = path.with_suffix(f".{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temporary.replace(path)
    return int(failed)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recovery-for", type=datetime.fromisoformat,
                        help="Identify a manual recovery by the failed task's start time with UTC offset")
    args = parser.parse_args()
    if args.recovery_for and (args.recovery_for.tzinfo is None or args.recovery_for >= datetime.now(timezone.utc)):
        parser.error("Recovery requires a past task start with time zone")
    launched = datetime.now(timezone.utc)
    try:
        result = main(recovery_for=args.recovery_for, launched=launched)
    except Exception as exc:
        # pythonw has no console. Keep failures separate from completed verification receipts.
        folder = Path(__file__).resolve().parent.parent / "logs" / "daily-failures"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / (launched.isoformat().replace(":", "-") + ".json")).open("x", encoding="utf-8") as out:
            json.dump({"started_at": launched.isoformat(), "failed_at": datetime.now(timezone.utc).isoformat(),
                       "manual_recovery_for": args.recovery_for.isoformat() if args.recovery_for else None,
                       "error_type": type(exc).__name__}, out, indent=2)
        raise
    raise SystemExit(result)
