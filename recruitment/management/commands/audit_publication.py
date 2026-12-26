"""Read-only publication review, including document integrity checks."""

from collections import Counter
import json

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from recruitment.models import Notification
from recruitment.readiness import readiness


class Command(BaseCommand):
    help = "Report publication blockers and verification gaps. Never changes review status."

    def add_arguments(self, parser):
        parser.add_argument("--notice", type=int)
        parser.add_argument("--details", action="store_true")

    def handle(self, *args, **options):
        notices = Notification.objects.filter(review_state="pending").prefetch_related(
            "posts", "revisions"
        ).order_by("pk")
        if options["notice"] is not None:
            notices = notices.filter(pk=options["notice"])
        counts, blockers, warnings = Counter(), Counter(), Counter()
        rows = []
        today = timezone.localdate()
        for notice in notices.iterator(chunk_size=25):
            posts = list(notice.posts.all())
            report = readiness(notice, posts, verify_file=True)
            blockers.update(report["blockers"])
            warnings.update(report["warnings"])
            counts["pending"] += 1
            counts["blocked" if report["blockers"] else "awaiting_decision"] += 1
            if notice.expired(today):
                counts["deadline_passed"] += 1
            if options["details"] or options["notice"] is not None:
                rows.append({"id": notice.pk, "deadline": notice.deadline_label,
                             "posts": len(posts), **report})
        if options["notice"] is not None and not rows:
            raise CommandError("No matching pending notice.")
        self.stdout.write(json.dumps({"counts": counts, "blockers": blockers,
                                      "warnings": warnings, "notices": rows}, sort_keys=True))
