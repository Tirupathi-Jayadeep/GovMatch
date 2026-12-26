"""Read-only aggregate indicators for the deployment operator."""

import json
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Count, Min
from django.utils import timezone

from accounts.models import AuthThrottleBucket
from notifications.models import Alert
from recruitment.ingestion.runner import SCRAPERS, source_record
from recruitment.ingestion.http import IngestionError
from recruitment.core import REGISTRY
from recruitment.models import IngestionRun, Notification


def source_coverage(now):
    inventory = {}
    for code in sorted(set(settings.INGESTION_ENABLED_SOURCES) | set(SCRAPERS)):
        if code not in SCRAPERS:
            inventory[code] = {"state": "unsupported"}
            continue
        try:
            source = source_record(code, dry_run=True)
        except IngestionError as exc:
            inventory[code] = {"state": "failed", "errors": [exc.code]}
            continue
        run = IngestionRun.objects.filter(source_code=code).order_by("-started_at", "-pk").first()
        if code not in settings.INGESTION_ENABLED_SOURCES or not source.enabled:
            state = "disabled"
        elif not run:
            state = "never_run"
        elif run.status == "success" and not run.stats.get("discovered") and not run.stats.get("empty_reason"):
            state = "unverified_empty_listing"
        elif run.status == "success" and (
            not run.finished_at or run.finished_at < now - timedelta(days=1)
        ):
            state = "stale"
        else:
            state = run.status
        inventory[code] = {
            "state": state,
            "category": REGISTRY[code].category if code in REGISTRY else None,
            "verified_documents": len(run.stats.get("documents", [])) if run else 0,
            "last_attempt": run.started_at if run else None,
            "discovered": run.stats.get("discovered") if run else None,
            "empty_reason": run.stats.get("empty_reason") if run else None,
            "listing_window": run.stats.get("listing_window") if run else None,
            "errors": run.error_codes if run else [],
        }
    return inventory


class Command(BaseCommand):
    help = "Report aggregate mail backlog, ingestion outcomes and expired throttles without writes."

    def handle(self, *args, **options):
        now = timezone.now()
        inventory = source_coverage(now)
        alert_states = Alert.objects.order_by().values("email_state").annotate(
            count=Count("pk"), oldest=Min("created_at"),
        )
        stats = {
            "checked_at": now.isoformat(),
            "mail": {
                row["email_state"]: {
                    "count": row["count"],
                    "oldest_age_seconds": max(0, int((now - row["oldest"]).total_seconds())),
                }
                for row in alert_states
            },
            "expired_auth_throttles": AuthThrottleBucket.objects.filter(expires_at__lte=now).count(),
            "stuck_mail_claims": Alert.objects.filter(
                email_state=Alert.EmailState.SENDING, email_attempted_at__lt=now - timedelta(hours=1),
            ).count(),
            "ingestion": {
                "by_source": inventory,
                "current_notices_by_review": {
                    row["review_state"]: row["count"]
                    for row in Notification.objects.filter(is_current=True).order_by()
                    .values("review_state").annotate(count=Count("pk"))
                },
                "enabled_sources": sum(
                    item["state"] not in {"disabled", "unsupported"} for item in inventory.values()
                ),
                "last_success": IngestionRun.objects.filter(
                    status="success", finished_at__isnull=False,
                    source_code__in=settings.INGESTION_ENABLED_SOURCES,
                )
                .order_by("-finished_at").values_list("finished_at", flat=True).first(),
                "unsuccessful_runs_24h": IngestionRun.objects.filter(
                    status__in=("partial", "failed", "blocked"),
                    finished_at__gte=now - timedelta(days=1),
                ).count(),
                "old_running_runs": IngestionRun.objects.filter(
                    status="running", started_at__lt=now - timedelta(hours=1),
                ).count(),
            },
        }
        self.stdout.write(json.dumps(stats, default=str, sort_keys=True))
