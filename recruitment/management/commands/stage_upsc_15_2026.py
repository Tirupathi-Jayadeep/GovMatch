"""Stage a manually transcribed official example. Never publish or edit existing records."""

import hashlib
from datetime import date, time

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from recruitment.models import Notification, Post, Source

from eligibility.counsel import PATHWAYS, URL

KEY = hashlib.sha256(b"UPSC:15/2026:26121501212").hexdigest()


class Command(BaseCommand):
    help = "Validate UPSC 15/2026. Use --stage to create one pending review record."

    def add_arguments(self, parser):
        parser.add_argument("--stage", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        source = Source.objects.select_for_update().filter(
            Q(code="UPSC") | Q(name="UPSC", code__isnull=True)
        ).order_by("code", "pk").first()
        if not source:
            raise CommandError("Configure the UPSC source before staging this notice.")
        existing = Notification.objects.filter(
            Q(ingestion_key=KEY) | Q(url=URL) | Q(title__contains="26121501212")
        ).first()
        if existing:
            self.stdout.write(f"Existing notice {existing.pk} left unchanged ({existing.review_state}).")
            return
        notice = Notification(
            source=source, title="UPSC 15/2026 · Assistant Legislative Counsel · 26121501212",
            url=URL, apply_url="https://upsconline.nic.in/", ingestion_key=KEY,
            age_cutoff_date=date(2027, 1, 1), last_date=date(2027, 1, 1),
            closing_time=time(18), review_state="pending",
        )
        notice.full_clean()
        post = Post(
            notification=notice, post_name="Assistant Legislative Counsel (Indian Legal Service IV)",
            description=(
                "Legislative Department, Ministry of Law and Justice. Permanent Group A, New Delhi. "
                "Eight posts re-advertised. UPSC cancelled 26091202226 under 12/2026. "
                "A new application is required for 26121501212. "
                "Manual summary checked 21 December 2026. See pages 1–6 for scope, "
                "qualifications, cancellation and deadline. Application window also reported "
                "by PIB release 2349229."
            ),
            vacancies=8, salary="Pay matrix level 11",
            qualification_text=PATHWAYS["common"], pathways=PATHWAYS,
            needs_review=True, confidence="medium",
        )
        post.full_clean(exclude=["notification"])
        if not options["stage"]:
            self.stdout.write(f"Validated {notice.title}. No writes.")
            return
        notice.save()
        post.notification = notice
        post.full_clean()
        post.save()
        self.stdout.write(f"Pending notice {notice.pk}, post {post.pk}. Review before publication.")
