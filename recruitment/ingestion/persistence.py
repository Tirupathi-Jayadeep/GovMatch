"""Validated, idempotent PostgreSQL snapshots and human publication decisions."""

import hashlib
import json
import re

from django.db import transaction
from django.db.models import Q
from recruitment.core import REGISTRY
from recruitment.ingestion import core_evidence

from recruitment.ingestion.classifier import classify_document_type
from recruitment.ingestion.extractor import scoped_cutoff, extract_scoped_posts
from recruitment.ingestion.http import IngestionError, canonical_url
from recruitment.ingestion.pdf import extract_text, store_pdf
from recruitment.models import Notification, Post, Source
from recruitment.validators import pdf_location


def prepare_item(item, content):
    url = canonical_url(item.url)
    apply_url = canonical_url(item.apply_url) if item.apply_url else None
    if item.pdf_url:
        canonical_url(item.pdf_url)
    core = item.source_code in REGISTRY
    if core:
        from urllib.parse import urlsplit

        if (item.pdf_url != item.url or urlsplit(url).hostname not in REGISTRY[item.source_code].documents):
            raise IngestionError("unverified_document")
        pages, total = core_evidence.read_pages(content)
        text = "\f".join(pages)
    else:
        text = extract_text(content) if content is not None else ""
    content_hash = hashlib.sha256(
        content if content is not None else item.title.encode()
    ).hexdigest()
    # Discovery often substitutes today's date when no publication date exists;
    # exclude that unstable fallback from identity so unchanged notices stay idempotent.
    identity = {
        "url": url,
        "content": content_hash,
        "title": item.title.strip(),
        "deadline": str(item.last_date),
        "apply": apply_url,
        "published": None if item.publication_inferred else str(item.published_on),
    }
    if item.closing_time:
        identity["closing_time"] = item.closing_time.isoformat()
    if core:
        identity["source"] = item.source_code
    if item.source_code.startswith("AP_"):
        identity.update(source=item.source_code, listing=item.review_context)
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    notification = Notification(
        title=item.title.strip(),
        url=url,
        apply_url=apply_url,
        published_on=item.published_on,
        last_date=item.last_date,
        closing_time=item.closing_time,
        age_cutoff_date=scoped_cutoff(text) if text and not core else None,
        raw_text=text or None,
        status="corrigendum" if classify_document_type(item.title, url) == "corrigendum" else "new",
        ingested_by="scraper",
        review_state="pending",
        ingestion_key=key,
        content_hash=content_hash,
    )
    notification.full_clean(exclude=["source", "ingestion_key"])
    if core:
        posts = core_evidence.stage(notification, item, pages, total, content=content)
        notification.full_clean(exclude=["source", "ingestion_key"])
        for post in posts:
            post.full_clean(exclude=["notification"])
        return notification, posts
    if item.source_code.startswith("AP_"):
        notification.age_cutoff_date = None
        return notification, [Post(
            notification=notification, post_name="District recruitment — verify individual posts",
            description=item.review_context, needs_review=True, confidence="low",
        )]
    if item.source_code == "APCRDA":
        from recruitment.ingestion.apcrda import extract_contracts
        from recruitment.ingestion.scrapers.apcrda import APCRDAScraper

        APCRDAScraper.validate_document(item, content)
        notification.age_cutoff_date = None
        return notification, extract_contracts(notification)
    posts = []
    signatures = set()
    for extracted in extract_scoped_posts(text) if text else []:
        values = extracted.model_dump()
        # The original title detector can emit both a labelled heading and its
        # role text. Collapse only identical criteria after removing that label.
        values["post_name"] = re.sub(
            r"^(?:name of (?:the )?post|post name|designation)\s*[:\-–]\s*",
            "",
            values["post_name"],
            flags=re.I,
        ).strip()
        signature = json.dumps(
            {**values, "post_name": values["post_name"].casefold()}, sort_keys=True
        )
        if signature in signatures:
            continue
        signatures.add(signature)
        values["source_clause"] = values.pop("quoted_clause", None)
        values["needs_review"] = True  # Predicted confidence is never administrative verification.
        post = Post(notification=notification, **values)
        post.full_clean(exclude=["notification"])
        posts.append(post)
    if not posts:
        posts = [
            Post(
                notification=notification,
                post_name="Recruitment post — details require review",
                confidence="low",
                needs_review=True,
            )
        ]
    return notification, posts


def same_ibps_listing(prior, notice):
    """A homepage link can move to the cycle archive with a date and slug prefix."""
    def label(value):
        return re.sub(
            r"^(?:management-trainees|clerical-cadre|rural-bank|specialist-officers)-[ivxl]+"
            r" · (?:\d{1,2} [A-Z][a-z]{2} \d{4} )?", "", value,
        )

    return bool(
        prior.content_hash and prior.content_hash == notice.content_hash and prior.url == notice.url
        and prior.apply_url == notice.apply_url and prior.last_date == notice.last_date
        and prior.closing_time == notice.closing_time
        and (not prior.published_on or not notice.published_on or prior.published_on == notice.published_on)
        and label(prior.title) == label(notice.title)
    )


def persist_item(source, item, content, *, dry_run=False):
    notification, posts = prepare_item(item, content)
    duplicate = Q(ingestion_key=notification.ingestion_key)
    if content is not None and not item.source_code.startswith("AP_") and item.source_code not in REGISTRY:
        mirror = Q(
            source_id=source.pk,
            title__iexact=notification.title,
            content_hash=notification.content_hash,
            last_date=notification.last_date,
            closing_time=notification.closing_time,
            apply_url=notification.apply_url,
        )
        if not item.publication_inferred:
            mirror &= Q(published_on=notification.published_on)
        duplicate |= mirror
    def reconcile():
        existing = Notification.objects.filter(duplicate).first()
        if item.source_code in REGISTRY:
            if source.code != item.source_code:
                raise IngestionError("source_mismatch")
            previous = Notification.objects.filter(source_id=source.pk, ingested_by="scraper")
            prior = previous.filter(url=notification.url).order_by("-pk").first()
            if item.source_code == "IBPS_CRP" and prior and same_ibps_listing(prior, notification):
                return prior
            if existing and prior and existing.pk != prior.pk:
                raise IngestionError("historical_version_returned")
            if (not prior and item.source_code == "APPSC"
                    and notification.content_hash == core_evidence.EXTENSION):
                prior = previous.filter(content_hash=core_evidence.GROUP).order_by("-pk").first()
            if prior and not existing:
                notification.supersedes = prior
                notification.status = "corrigendum"
            return existing
        if item.source_code == "APCRDA":
            # Title is generated from the unique listing number/year, independently
            # verified in the PDF. Never link by URL alone or infer a withdrawal.
            if source.code != "APCRDA":
                raise IngestionError("source_mismatch")
            prior = Notification.objects.filter(
                source_id=source.pk, ingested_by="scraper", title=notification.title,
                ingestion_key__isnull=False,
            ).order_by("-pk").first()
            if existing and (not prior or existing.pk != prior.pk):
                raise IngestionError("apcrda_version_conflict")
            if prior and not existing:
                notification.supersedes = prior
        return existing

    if dry_run:
        existing = reconcile()
        return ("duplicate", existing) if existing else ("created", notification)
    name = None
    try:
        with transaction.atomic():
            source = Source.objects.select_for_update().get(pk=source.pk)
            existing = reconcile()
            if existing:
                return "duplicate", existing
            notification.source = source
            notification.full_clean()
            if content is not None:
                name = store_pdf(content)
                notification.pdf_path = name
            notification.save()
            for post in posts:
                post.notification = notification
                post.full_clean()
                post.save()
    except Exception:
        if name:
            pdf_location(name).unlink(missing_ok=True)
        raise
    return "created", notification
