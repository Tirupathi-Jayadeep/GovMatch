"""Opt-in live rehearsal via scripts/verify_postgres.py scripts.verify_core_live."""
import json
import os
import tempfile
from pathlib import Path

from django.core import mail
from django.db import connection
from django.test import TestCase, override_settings

from notifications.models import Alert
from recruitment.core import REGISTRY
from recruitment.ingestion.core_evidence import CSA, EXTENSION, GROUP
from recruitment.ingestion.runner import run_ingestion
from recruitment.models import IngestionRun, Notification
from recruitment.validators import pdf_location


class PublicCoreRehearsal(TestCase):
    def test_local_staging(self):
        import hashlib

        name = os.environ.get("GOVMATCH_FRESH_TEST_DB")
        self.assertTrue(name and name.startswith("govmatch_verify_"))
        self.assertEqual(connection.settings_dict["NAME"], name)
        self.assertFalse(Notification.objects.exists())
        with tempfile.TemporaryDirectory() as folder, override_settings(
            RECRUITMENT_PDF_ROOT=Path(folder), INGESTION_ENABLED_SOURCES=list(REGISTRY),
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        ):
            for code in REGISTRY:
                report, = run_ingestion(source=code)
                run = IngestionRun.objects.get(source_code=code)
                self.assertTrue(run.finished_at)
                self.assertEqual(run.status, report["status"])
                for receipt in run.stats.get("documents", []):
                    notice = Notification.objects.get(pk=receipt["notice"])
                    self.assertEqual(notice.review_state, "pending")
                    self.assertEqual(hashlib.sha256(pdf_location(notice.pdf_path).read_bytes()).hexdigest(),
                                     receipt["sha256"])
                    self.assertFalse(notice.posts.filter(needs_review=False).exists())
                print("SOURCE", code, json.dumps({key: report.get(key) for key in (
                    "status", "discovered", "created", "duplicate", "skipped", "errors", "error_codes"
                )}), flush=True)
            for notice in Notification.objects.filter(content_hash__in=[GROUP, EXTENSION, CSA]):
                print("REFERENCE", notice.content_hash, notice.last_date, notice.closing_time,
                      notice.supersedes_id, list(notice.posts.values_list("post_name", "source_page")),
                      flush=True)
                if notice.content_hash == EXTENSION and Notification.objects.filter(content_hash=GROUP).exists():
                    self.assertEqual(notice.supersedes.content_hash, GROUP)
            self.assertFalse(Alert.objects.exists())
            self.assertFalse(mail.outbox)
            print("STAGED", Notification.objects.count(), "in test transaction", flush=True)
