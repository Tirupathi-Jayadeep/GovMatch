import json
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase

from recruitment.ingestion import ssc_evidence as ssc


class EvidenceTests(SimpleTestCase):
    def setUp(self):
        try:
            self.index = ssc.load_index()
        except (FileNotFoundError, ModuleNotFoundError):
            self.skipTest("SSC research packets not included in release archive")

    def run_report(self, *args):
        output = StringIO()
        call_command("reconcile_ssc_evidence", *args, stdout=output)
        return json.loads(output.getvalue())

    def test_offline_coverage_and_never_authoritative(self):
        stats = self.run_report()
        self.assertEqual(stats["total"], 386)
        self.assertEqual(stats["base_dob_windows"], 386)
        self.assertEqual(stats["missing_qualifications"], 325)
        self.assertEqual(stats["receipts_without_summary"], 291)
        self.assertEqual(stats["conditional_qualifications"], 61)
        self.assertEqual(stats["subject_receipts"], 352)
        self.assertEqual(stats["without_subject_receipt"], 34)
        self.assertEqual(stats["statuses"], {"unverified": 350, "cancelled": 3, "withdrawn": 33})
        self.assertEqual(stats["additional_revision_scope"], {
            "pay": 1, "cancelled": 1, "disability_suitability": 13, "scoring": 30,
        })
        for record in self.index.values():
            result = ssc.report(record, self.index)
            self.assertTrue(result["review_required"])
            self.assertIn("historical_snapshot", result["blockers"])
            if not record["detail"]:
                self.assertIsNone(result["qualification"])

    def test_qualification_scope_and_explicit_dates(self):
        alternate = self.run_report("--code", "NR10326")["qualification"]["routes"]
        self.assertEqual([path["branches"] for path in alternate],
                         [["Botany", "Zoology"], ["Agriculture"]])
        self.assertEqual(self.run_report("--code", "MP12926")["qualification"]["routes"][0]
                         ["experience_years"], 2)
        self.assertIsNone(self.run_report("--code", "CR10226")["qualification"])
        self.assertIsNone(self.run_report("--code", "KK14326")["qualification"])
        result = self.run_report("--code", "sr10326")
        routes = result["qualification"]["routes"]
        self.assertEqual([route["experience_years"] for route in routes], [1, None])
        self.assertEqual(result["base_dob_inclusive"]["earliest"], "2001-01-02")
        self.assertEqual(result["original_qualification_cutoff"], "2026-05-04")
        result = self.run_report("--code", "KK13526")
        self.assertIn("cancelled", result["blockers"])
        self.assertIn("portal_active_despite_cancellation", result["conflicts"])
        self.assertIn("cancellation", result["evidence"])

    def test_full_board_amendments_are_scoped(self):
        cancelled = self.run_report("--code", "MP10826")
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertIn("portal_active_despite_cancellation", cancelled["conflicts"])
        self.assertIn("cancellation", cancelled["evidence"])
        self.assertEqual(self.index["MP11626"]["status"], "unverified")
        self.assertNotIn("revision", self.index["NE11426"])
        self.assertNotIn("revision", self.index["NE14526"])
        for code in ("NE11526", "NE14426"):
            self.assertEqual(self.index[code]["revision"]["kind"], "scoring")
        self.assertEqual(self.index["ER14426"]["evidence"]["corrigendum"]["page"], 2)
        self.assertEqual(self.index["NE10526"]["revision"]["kind"], "disability_suitability")

    def test_only_exact_pending_reconciliation(self):
        ad = self.index["SR10326"]["evidence"]["advertisement"]
        notice = SimpleNamespace(
            source=SimpleNamespace(code="SSC"), url=ad["path"], content_hash=ad["sha256"],
            age_cutoff_date=None, review_state="pending", is_current=True,
        )
        post = SimpleNamespace(
            notification=notice, post_name="SR10326 Farm Assistant", age_min=None, age_max=28,
            vacancies=None, qualification_text="", required_degree=None, pathways={},
        )
        with patch("recruitment.models.Post.objects.select_related") as query:
            query.return_value.get.return_value = post
            result = self.run_report("--post-id", "1")
        self.assertIn("different_age_max", result["conflicts"])
        self.assertIn("age_min", result["missing_in_staged_record"])
        self.assertIsNone(post.age_min)
        for field, value in [
            ("content_hash", "0" * 64), ("review_state", "approved"),
            ("source", SimpleNamespace(code="UPSC")), ("url", "https://ssc.gov.in/other"),
            ("is_current", False),
        ]:
            with patch.object(notice, field, value), self.assertRaises(ValueError):
                ssc.reconcile(post, self.index)
        for title in ["Farm Assistant", "SR10326 KK11426 Farm Assistant", "SR10326 Engineer",
                      "SR10326 Farm Assistant SR10326"]:
            with patch.object(post, "post_name", title), self.assertRaises(ValueError):
                ssc.reconcile(post, self.index)
        for code, row in self.index.items():
            post.post_name = f"{row['title']} ({code})"
            ad = row["evidence"]["advertisement"]
            notice.url, notice.content_hash = ad["path"], ad["sha256"]
            self.assertEqual(ssc.reconcile(post, self.index)["code"], code)

    def test_tamper_and_network_drift(self):
        with patch.object(ssc, "PIN", "0" * 64), self.assertRaises(CommandError):
            self.run_report()
        with patch.object(ssc, "download_pdf", return_value=b"changed") as fetch:
            with self.assertRaises(CommandError):
                self.run_report("--verify-live")
            self.assertEqual(fetch.call_count, 10)
        with self.assertRaises(CommandError):
            self.run_report("--code", "XX00000")
