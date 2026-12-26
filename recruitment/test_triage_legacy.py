from datetime import date
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from recruitment.management.commands.triage_legacy import classify, cycle_hint, windows
from recruitment.models import LegacyImportRecord, LegacyImportRun, Notification


class EvidenceTests(SimpleTestCase):
    def test_extension_retains_both_dates_but_excludes_payment_only(self):
        text = ("Online Registration of Applications and Payment of Fees "
                "01.09.2026 to 21.09.2026 01.09.2026 to 27.09.2026 "
                "Payment of fees 01.09.2026 to 29.09.2026")
        self.assertEqual(windows(text), [("2026-09-01", "2026-09-21"),
                                         ("2026-09-01", "2026-09-27")])
        with self.assertRaises(ValueError):
            windows("Online registration by candidates 01.09.2026 to 31.08.2026")

    def test_cycle_boundaries(self):
        self.assertEqual(cycle_hint("CRP-RRBs-XV"), "RRB XV")
        self.assertEqual(cycle_hint("CRP-Clerks-XIV"), "CSA/Clerks XIV")
        self.assertIsNone(cycle_hint("CRP-RRB-XVII"))
        self.assertIsNone(cycle_hint("CRP-RRBs-XV CRP-RRBs-XIV"))

    def test_bound_pdf_and_stale_text(self):
        url = "https://www.ibps.in/wp-content/uploads/test.pdf"
        n = Notification(title="CRP-RRBs-XV", url=url, pdf_path="test.pdf")
        with TemporaryDirectory() as root, self.settings(RECRUITMENT_PDF_ROOT=root):
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((40, 40),
                    "Online registration by candidates 01.09.2026 to 21.09.2026")
                data = pdf.tobytes()
            Path(root, n.pdf_path).write_bytes(data)
            hashes = {url: sha256(data).hexdigest()}
            today = date(2026, 9, 22)
            self.assertEqual(classify(n, set(), {}, today)["action"], "evidence_conflict")
            self.assertEqual(classify(n, set(), hashes, today)["action"], "past_window")
            self.assertEqual(classify(n, set(), hashes, date(2026, 9, 21))["action"],
                             "verify_window")
            n.title = "Corrigendum CRP-RRBs-XV"
            self.assertEqual(classify(n, set(), hashes, today)["action"], "amendment")
            n.raw_text = "Edited"
            self.assertEqual(classify(n, set(), hashes, today)["action"], "evidence_conflict")


class TriageTests(TestCase):
    def test_only_pending_completed_imports_and_no_mutations(self):
        run = LegacyImportRun.objects.create(state="complete", source_sha256="a" * 64)
        directory = "https://www.ibps.in/index.php/management-trainees"
        seed = "https://ssc.gov.in/api/attachment/uploads/cgl_notification_latest.pdf"
        Notification.objects.create(title="New", url=seed)
        ids = []
        for url in (directory, directory + "/", seed, seed):
            n = Notification.objects.create(title="Imported", url=url)
            ids.append(n.pk)
            LegacyImportRecord.objects.create(run=run, source_id=str(n.pk),
                source_table="notifications", target_model="recruitment.Notification",
                target_id=n.pk)
        Notification.objects.filter(pk=ids[-1]).update(review_state="rejected")
        out = StringIO()
        with self.assertNumQueries(1):
            call_command("triage_legacy", stdout=out)
        summary = json.loads(out.getvalue())
        self.assertEqual(summary["counts"], {"directory": 2, "seed_match": 1})
        self.assertEqual(summary["possible_directory_duplicates"], [ids[:2]])
        self.assertNotIn("notices", summary)
        self.assertEqual(Notification.objects.filter(review_state="pending").count(), 4)
        from accounts.models import User
        reviewer = User.objects.create_superuser(email="review@example.invalid", password=None)
        self.client.force_login(reviewer)
        current = self.client.get("/admin/review/")
        historical = self.client.get("/admin/review/?historical=1")
        self.assertEqual(current.context["pending_notifications"].paginator.count, 1)
        self.assertEqual(historical.context["pending_notifications"].paginator.count, 3)
        self.assertContains(historical, "Historical import. Re-establish")
