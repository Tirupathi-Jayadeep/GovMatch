"""Transport recovery and positive observations used only for change comparisons."""
from copy import deepcopy
from io import StringIO
import json
import socket
import time
from urllib.parse import urlsplit

from django.core.management import call_command
from django.core.management.base import CommandError


def wait_for_network(codes):
    """Give Windows time to reconnect on resume. Never reuse probe addresses for HTTP."""
    from recruitment.core import REGISTRY

    hosts = [urlsplit(REGISTRY[c].listing).hostname for c in codes if c in REGISTRY]
    if not hosts:
        return "no_core_sources"
    deadline = time.monotonic() + 300
    waited = False
    while True:
        for host in hosts:
            try:
                if socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
                    return "reconnected" if waited else "ready"
            except OSError:
                pass
            if time.monotonic() >= deadline:
                return "timeout"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "timeout"
        time.sleep(min(30, remaining))
        waited = True


def collect(source=None):
    output = StringIO()
    try:
        call_command("run_ingestion", stdout=output, stderr=StringIO(), **({"source": source} if source else {}))
    except CommandError:
        # run_ingestion writes a structured partial report before raising.
        pass
    try:
        report = json.loads(output.getvalue())
        if report["dry_run"] is not False or not isinstance(report["sources"], list):
            raise ValueError
        return report
    except (ValueError, KeyError, TypeError):
        return {"sources": [], "error": "ingestion_did_not_complete"}


def daily_sources():
    report = collect()
    retry = []
    for i, row in enumerate(report["sources"]):
        errors = set(row.get("error_codes", ()))
        if (row.get("status") in ("failed", "partial") and errors
                and errors <= {"network_failed", "dns_failed"} and not row.get("created")):
            retry.append(i)
    if retry:
        time.sleep(60)
    for i in retry:
        first = report["sources"][i]
        code = first["source"]
        rows = collect(code)["sources"]
        entry = {"source": code, "first_status": first["status"], "errors": first["error_codes"],
                 "retry_status": "incomplete"}
        report.setdefault("transport_retries", []).append(entry)
        if len(rows) == 1 and rows[0].get("source") == code:
            entry["retry_status"] = rows[0]["status"]
            if rows[0]["status"] in {"success", "partial"}:
                report["sources"][i] = rows[0]
    return report


def comparison_snapshot(previous, current):
    """Compact last observations. Never supply them to ingestion or eligibility."""
    snap = deepcopy(previous.get("comparison_snapshot", {}))
    sources = {row["source"]: row for row in snap.get("sources", [])}
    categories = snap.setdefault("categories", {})
    for receipt in (previous, current):
        when = receipt.get("finished_at")
        for row in receipt.get("sources", []):
            code = row["source"]
            window = row.get("listing_window", {})
            if not window.get("pages"):
                continue
            last = sources.get(code, {}).get("listing_window", {})
            if not window.get("links") and not window.get("verified_empty") and row.get("status") != "success":
                continue
            retained = {k: deepcopy(window[k]) for k in
                        ("pages", "links", "exams", "advertisements", "sbi_listings") if k in window}
            if row.get("status") != "success":
                for field in ("links", "exams", "advertisements", "sbi_listings"):
                    retained[field] = {**last.get(field, {}), **retained.get(field, {})}
            sources[code] = {"source": code, "observed_at": when, "listing_window": retained}
        current_categories = receipt.get("categories", {})
        rss = current_categories.get("UPSC", {}).get("rss", {})
        if (rss.get("status") == "listing_only" and rss.get("url") == "https://cms.upsc.gov.in/rss-feed/"
                and rss.get("advertisements")):
            categories["UPSC"] = {"rss": {**rss, "observed_at": when}}
        for name, group, field, valid in (
            ("Railway", "annexures", "sha256", ("verified_original", "changed")),
            ("Banking", "sbi_registrations", "closing", ("registration_only",)),
        ):
            bucket = categories.setdefault(name, {}).setdefault(group, {})
            for key, data in current_categories.get(name, {}).get(group, {}).items():
                if data.get("status") in valid and data.get(field) and data.get("url"):
                    bucket[key] = {"url": data["url"], "status": data["status"], field: data[field],
                                   "observed_at": when}
    snap["sources"] = list(sources.values())
    return snap
