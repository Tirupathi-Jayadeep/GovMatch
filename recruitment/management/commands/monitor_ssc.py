"""Track a bounded official SSC board window without staging or publishing jobs."""

import hashlib
import json
import os
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from recruitment.ingestion.http import IngestionError, SafeHTTPClient
from recruitment.ingestion.pdf import download_pdf
from recruitment.ingestion.scrapers.ssc import BOARD_SIZE, board_items, board_page_size, board_url


# Official 9 September entry observed on page eight on 22 December 2026.
BASELINE = "jz70snhcl6wocxrbnkc8t"


def read_page(client, page, size=BOARD_SIZE):
    response = client.get(board_url(page, size))
    origin = urlsplit(str(response.url))
    if (origin.scheme, origin.netloc) != ("https", "ssc.gov.in"):
        raise ValueError("Unexpected host")
    body = response.json()
    meta, rows = body["paginate"], body["data"]
    total = meta["totalRecords"]
    size = board_page_size(meta, page, size)
    if (
        str(body["statusCode"]) != "200" or meta["currentPage"] != page
        or type(total) is not int or not isinstance(rows, list)
        or str(meta.get("totalPerpage", BOARD_SIZE)) != str(size)
        or not rows or len(rows) != min(size, total - (page - 1) * size)
    ):
        raise ValueError("Incomplete SSC page")
    items = {}
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or key in items:
            raise ValueError("Invalid SSC identifier")
        documents = list(board_items(row))
        items[key] = {"title": documents[0].title, "urls": sorted(d.url for d in documents)}
    return total, items


def scan(client, previous, *, full=False):
    anchor = previous["head"] if previous is not None else BASELINE
    rows = {}
    # Leave room for robots, tracked PDFs, first-page replay and retries.
    size = BOARD_SIZE
    for page in range(1, 86 if full else 17):
        total, batch = read_page(client, page, size)
        if page == 1:
            first = (total, list(batch.items()))
            if len(batch) in (10, 100) and total > len(batch):
                size = len(batch)
        if first[0] != total or rows.keys() & batch.keys():
            raise ValueError("Inconsistent pagination")
        rows.update(batch)
        if len(rows) == total or (not full and len(rows) >= 80 and anchor in rows):
            break
    if full and len(rows) != total:
        raise ValueError("Full inventory exceeds scan budget")
    if anchor not in rows:
        raise ValueError("Historical boundary missing")
    # Recheck the limited departmental examination chain, including same-URL edits.
    tracked = {}
    for row in rows.values():
        title = row["title"].lower()
        if "stenographer" in title and "limited departmental" in title and "2026" in title:
            for url in row["urls"]:
                if url in tracked:
                    continue
                if len(tracked) >= 8:
                    raise ValueError("PDF budget exceeded")
                tracked[url] = hashlib.sha256(download_pdf(client, url)).hexdigest()
    repeat_total, repeat = read_page(client, 1, size)
    if (repeat_total, list(repeat.items())) != first:
        raise ValueError("Board changed during scan")
    old = previous["records"] if previous is not None else {}
    hashes = previous["hashes"] if previous is not None else {}
    # An absent ID inside the shared prefix merits review. Rolling off the
    # trailing edge is expected and is not evidence of a withdrawal.
    prior_window = previous["window"] if previous is not None else []
    shared_end = max((i for i, key in enumerate(prior_window) if key in rows), default=-1)
    changes = {
        "added": sorted(rows.keys() - old.keys()) if previous is not None else [],
        "edited": sorted(k for k in rows.keys() & old.keys() if rows[k] != old[k]),
        "missing": sorted(set(prior_window if full else prior_window[:shared_end]) - rows.keys()),
        "pdf_changed": sorted(k for k in tracked.keys() & hashes.keys() if tracked[k] != hashes[k]),
    }
    now = timezone.now().isoformat()
    events = previous["events"] if previous is not None else []
    if any(changes.values()):
        events.append({
            "at": now, **changes,
            "before": {k: old[k] for k in changes["edited"]},
            "previous_hashes": {k: hashes[k] for k in changes["pdf_changed"]},
        })
    result = {
        "status": "success", "baseline": previous is None, "rows": len(rows), "full": full,
        "total": total, "pdf_checked": len(tracked), "checked_at": now, **changes,
    }
    return {
        "head": next(iter(rows)), "records": old | rows, "hashes": hashes | tracked,
        "events": events, "window": list(rows), "summary": result,
    }


class Command(BaseCommand):
    help = "Monitor official SSC headlines, links and selected PDFs in a local JSON ledger."

    def add_arguments(self, parser):
        parser.add_argument("--full", action="store_true",
                            help="Reconcile the full SSC listing into a separate ledger.")

    def handle(self, *args, **options):
        full = options["full"]
        path = settings.INGESTION_LOG_PATH.with_name("ssc-full.json" if full else "ssc-watch.json")
        try:
            old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            if path.exists() and (
                not isinstance(old, dict) or old["head"] != old["window"][0]
                or not set(old["window"]).issubset(old["records"])
            ):
                raise ValueError("Invalid SSC checkpoint")
            with SafeHTTPClient() as client:
                data = scan(client, old, full=full)
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(f".{os.getpid()}.tmp")
            temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
            temporary.replace(path)
        except (ValidationError, IngestionError, OSError, ValueError, KeyError,
                IndexError, TypeError, AttributeError) as exc:
            reason = exc.code if isinstance(exc, IngestionError) else "incomplete"
            self.stdout.write(json.dumps({"status": "failed", "reason": reason}))
            raise CommandError("SSC observation failed. Prior snapshot retained.") from exc
        self.stdout.write(json.dumps(data["summary"]))
