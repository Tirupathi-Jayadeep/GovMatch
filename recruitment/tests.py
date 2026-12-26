"""Phase 3 tests for recruitment app (Source, Notification, Post) on PostgreSQL."""

from datetime import date

from django.db import IntegrityError, connection
from django.test import TestCase
from django.utils import timezone

from recruitment.models import Notification, Post, Source


class RecruitmentModelsTests(TestCase):
    """Verify Source, Notification, and Post models, relationships, constraints, and deletions."""

    def test_source_unique_name_and_creation(self):
        """Source enforces unique name and stores TZ-aware last_checked timestamps."""
        src = Source.objects.create(
            name="SSC",
            base_url="https://ssc.gov.in",
            notifications_url="https://ssc.gov.in/notices",
            last_checked=timezone.now(),
        )
        self.assertTrue(src.robots_ok)
        self.assertTrue(timezone.is_aware(src.last_checked))

        with self.assertRaises(IntegrityError):
            Source.objects.create(
                name="SSC",
                base_url="https://ssc.gov.in",
                notifications_url="https://ssc.gov.in/notices",
            )

    def test_notification_nullable_source_and_set_null_on_delete(self):
        """Notification allows source=None and sets source=NULL when parent Source is deleted."""
        manual_notif = Notification.objects.create(
            source=None,
            title="Manual Gazette Notification",
            url="https://upsc.gov.in/manual.pdf",
            published_on=date(2026, 11, 1),
            last_date=date(2026, 12, 31),
        )
        self.assertIsNone(manual_notif.source)
        self.assertEqual(manual_notif.status, Notification.Status.NEW)
        self.assertEqual(manual_notif.ingested_by, Notification.IngestedBy.MANUAL)

        src = Source.objects.create(
            name="IBPS",
            base_url="https://www.ibps.in",
            notifications_url="https://www.ibps.in",
        )
        scraped_notif = Notification.objects.create(
            source=src,
            title="IBPS PO Recruitment 2026",
            url="https://www.ibps.in/po-2026.pdf",
            ingested_by=Notification.IngestedBy.SCRAPER,
            status=Notification.Status.REVIEWED,
        )
        self.assertEqual(src.notifications.count(), 1)

        # Deleting Source preserves historical Notification with source=None (SET_NULL)
        src.delete()
        scraped_notif.refresh_from_db()
        self.assertIsNone(scraped_notif.source)

    def test_post_creation_defaults_and_cascade_on_notification_delete(self):
        """Post belongs to Notification, defaults confidence to None, and cascades when Notification is deleted."""
        notif = Notification.objects.create(
            title="SSC CGL 2026",
            url="https://ssc.gov.in/cgl2026.pdf",
            age_cutoff_date=date(2026, 8, 1),
        )
        post = Post.objects.create(
            notification=notif,
            post_name="Assistant Section Officer",
            vacancies=500,
            age_min=20,
            age_max=30,
            required_degree="Bachelor's Degree",
            required_branch="Any",
            min_percentage=60.0,
        )
        self.assertIsNone(post.confidence)  # ADR-0001: never defaults to "high"
        self.assertFalse(post.needs_review)
        self.assertIn(post, notif.posts.all())

        # Deleting Notification cascades to Post
        notif.delete()
        self.assertFalse(Post.objects.filter(pk=post.pk).exists())

    def test_recruitment_postgres_indexes_exist(self):
        """Verify declared composite and lookup indexes exist in PostgreSQL."""
        with connection.cursor() as cur:
            cur.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename IN ('recruitment_notification', 'recruitment_post')"
            )
            idx_names = {row[0] for row in cur.fetchall()}
        self.assertIn("idx_notif_source_lastdate", idx_names)
        self.assertIn("idx_notif_url", idx_names)
        self.assertIn("idx_post_review_conf", idx_names)
