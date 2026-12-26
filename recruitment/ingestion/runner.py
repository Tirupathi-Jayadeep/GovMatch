"""Standalone ingestion orchestration; network, parsing and persistence are separate."""

import hashlib
import logging
from contextlib import contextmanager
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from recruitment.ingestion.classifier import classify_document_type
from recruitment.ingestion.http import IngestionError, SafeHTTPClient, canonical_url
from recruitment.ingestion.pdf import download_pdf
from recruitment.ingestion.persistence import persist_item
from recruitment.ingestion.scrapers import SCRAPERS
from recruitment.models import IngestionRun, Notification, Source
from recruitment.deadlines import expired_filter, ist_now
from recruitment.core import REGISTRY

logger = logging.getLogger("recruitment.ingestion")
LOCK_KEY = 71674219


@contextmanager
def ingestion_lock():
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [LOCK_KEY])
        if not cursor.fetchone()[0]:
            raise IngestionError("ingestion_already_running")
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [LOCK_KEY])


def source_record(code, *, dry_run):
    scraper = SCRAPERS[code]
    source = (
        Source.objects.filter(
            Q(code=code) | Q(code__isnull=True, name__in=[code, scraper.source_name])
        )
        .order_by("code", "pk")
        .first()
    )
    if source is None:
        source = Source(
            name=scraper.source_name,
            code=code,
            base_url=scraper.base_url,
            notifications_url=scraper.notices_url,
        )
    elif code in REGISTRY and (source.code != code or source.notifications_url != scraper.notices_url):
        raise IngestionError("core_source_registration_conflict")
    if not dry_run and source.enabled:
        source.code = code
        source.full_clean()
        source.save()
    return source


def run_source(code, *, dry_run=False, client_factory=SafeHTTPClient):
    source = source_record(code, dry_run=dry_run)
    stats = {key: 0 for key in ("discovered", "created", "duplicate", "skipped", "errors")}
    if not source.enabled:
        return {"source": code, "status": "disabled", **stats}
    run = None if dry_run else IngestionRun.objects.create(source=source, source_code=code)
    errors = []
    scraper = SCRAPERS[code](client=client_factory())
    try:
        items = scraper.scrape()
        if hasattr(scraper, "window"):
            stats["listing_window"] = scraper.window
        errors.extend(scraper.errors)
        stats["discovered"] = len(items)
        if code.startswith("AP_") and source.pk and not scraper.errors:
            now = ist_now()
            published = Notification.objects.filter(
                source=source, ingested_by="scraper", is_current=True,
                review_state="approved", last_date__isnull=False,
            ).exclude(status__in=["cancelled", "error"]).exclude(
                expired_filter(now.date(), clock=now.time())
            )
            missing = published.exclude(url__in=[item.url for item in items]).count()
            if missing:
                stats["missing_open_notices"] = missing
                errors.append("district_open_notice_missing")
        seen = set()
        simulated = set()
        for item in items[: settings.INGESTION_MAX_ITEMS]:
            try:
                if item.source_code != code:
                    raise IngestionError("source_mismatch")
                url = canonical_url(item.url)
                observation = (
                    url, item.title, item.last_date, item.closing_time, item.apply_url, item.pdf_url,
                    None if item.publication_inferred else item.published_on,
                )
                if observation in seen:
                    stats["duplicate"] += 1
                    continue
                if classify_document_type(item.title, url) in ("result", "admit_card"):
                    stats["skipped"] += 1
                    continue
                if item.apply_url:
                    canonical_url(item.apply_url)
                pdf_url = item.pdf_url or (
                    url if urlsplit(url).path.lower().endswith(".pdf") else None
                )
                content = None
                if pdf_url:
                    if code in REGISTRY:
                        content = download_pdf(scraper.client, pdf_url, allowed_hosts=REGISTRY[code].documents)
                    else:
                        content = download_pdf(scraper.client, pdf_url)
                outcome, snapshot = persist_item(source, item, content, dry_run=dry_run)
                if code in REGISTRY:
                    from recruitment.ingestion.core_evidence import review_delta

                    stats.setdefault("documents", []).append({
                        "url": url.split("?")[0], "sha256": snapshot.content_hash, "outcome": outcome,
                        "notice": snapshot.pk, "supersedes": snapshot.supersedes_id,
                        "text_available": bool((snapshot.raw_text or "").strip()),
                        "review_changes": review_delta(snapshot) if snapshot.supersedes_id else {},
                    })
                if dry_run and outcome == "created":
                    signature = (
                        snapshot.title.casefold(), snapshot.content_hash, snapshot.last_date,
                        snapshot.closing_time,
                        snapshot.apply_url, None if item.publication_inferred else snapshot.published_on,
                    ) if (content is not None and not code.startswith("AP_")
                          and code not in REGISTRY) else snapshot.ingestion_key
                    if signature in simulated:
                        outcome = "duplicate"
                    simulated.add(signature)
                seen.add(observation)
                stats[outcome] += 1
                if code.startswith("AP_"):
                    from recruitment.ingestion.district_evidence import check_listing_packet

                    checked = check_listing_packet(item, content, scraper.client)
                    if checked:
                        stats["verified_district_files"] = stats.get("verified_district_files", 0) + checked
            except (ValidationError, IngestionError, OSError) as exc:
                errors.append(
                    exc.code
                    if isinstance(exc, IngestionError)
                    else "invalid_document"
                    if isinstance(exc, ValidationError)
                    else "storage_failed"
                )
                stats["errors"] += 1
                if code in REGISTRY:
                    stats.setdefault("failed_documents", []).append({
                        "url_hash": hashlib.sha256(item.url.encode()).hexdigest(),
                        "reason": errors[-1],
                    })
                    if errors[-1] in {"retry_later", "retry_exhausted", "access_denied",
                                     "access_control_detected", "robots_denied"}:
                        break
            except Exception:
                errors.append("item_failed")
                stats["errors"] += 1
        if not items and not errors and not scraper.client.blocked:
            window = stats.get("listing_window", {})
            if window.get("verified_empty") is True:
                stats["empty_reason"] = "explicit_empty"
            elif window.get("rows") and window.get("excluded") == window["rows"]:
                stats["empty_reason"] = "all_excluded"
            else:
                errors.append("unverified_empty_listing")
        if len(items) > settings.INGESTION_MAX_ITEMS:
            stats["skipped"] += len(items) - settings.INGESTION_MAX_ITEMS
            errors.append("item_limit_reached")
    except Exception:
        errors.append("source_failed")
    finally:
        scraper.client.close()
    errors.extend(scraper.errors)
    if scraper.client.blocked and not (stats["created"] or stats["duplicate"]):
        status = "blocked"
        errors.append("robots_denied")
    elif errors:
        status = (
            "partial" if stats["created"] or stats["duplicate"] or stats["skipped"] else "failed"
        )
    else:
        status = "success"
    errors = sorted(set(errors))
    stats["errors"] = max(stats["errors"], len(errors))
    if not dry_run:
        now = timezone.now()
        Source.objects.filter(pk=source.pk).update(
            last_checked=now,
            robots_ok=not scraper.client.blocked,
            last_ingestion_status=status,
            last_ingestion_error=", ".join(errors)[:200],
        )
        IngestionRun.objects.filter(pk=run.pk).update(
            finished_at=now, status=status, stats=stats, error_codes=errors
        )
    logger.info(
        "source=%s status=%s created=%s duplicate=%s errors=%s",
        code,
        status,
        stats["created"],
        stats["duplicate"],
        stats["errors"],
    )
    return {"source": code, "status": status, **stats, "error_codes": errors}


def run_ingestion(*, source=None, dry_run=False, client_factory=SafeHTTPClient):
    enabled = settings.INGESTION_ENABLED_SOURCES
    codes = [source] if source else list(dict.fromkeys(enabled))
    if any(code not in SCRAPERS for code in codes) or source and source not in enabled:
        raise IngestionError("unknown_or_disabled_source")
    with ingestion_lock():
        results = []
        for code in codes:
            try:
                results.append(run_source(code, dry_run=dry_run, client_factory=client_factory))
            except Exception:
                logger.error("source=%s status=failed error=source_setup_failed", code)
                if not dry_run and code in REGISTRY:
                    IngestionRun.objects.create(source_code=code, finished_at=timezone.now(),
                                                status="failed", error_codes=["source_setup_failed"])
                results.append(
                    {"source": code, "status": "failed", "error_codes": ["source_setup_failed"]}
                )
        return results
