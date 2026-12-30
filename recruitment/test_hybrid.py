from dataclasses import replace
from datetime import date
from unittest.mock import patch

import pymupdf
from django.test import SimpleTestCase

from eligibility.evaluator import Evaluator, NotificationInput, OPTIONAL_REQUIREMENTS, PostInput, ProfileInput
from recruitment.ingestion.classifier import classify_document_type
from recruitment.ingestion.extractor import extract_scoped_posts, scoped_cutoff
from recruitment.ingestion.hybrid import analyze
from scripts.evaluate_golden_set import evaluate, metrics, score


class GoldenTests(SimpleTestCase):
    def test_missing_extra_wrong_and_zero(self):
        expected = [dict(post_name="A", age_min=20, vacancies=0),
                    dict(post_name="B", age_min=22, vacancies=None)]
        actual = [dict(post_name="a", age_min=19, vacancies=0), dict(post_name="C", age_min=18)]
        counts = score(expected, actual, ["age_min", "vacancies"])
        self.assertEqual(metrics(counts["posts"])["f1"], 0.5)
        self.assertEqual(counts["age_min"], {"tp": 0, "fp": 2, "fn": 2})
        self.assertEqual(metrics(counts["vacancies"])["precision"], 1)
        self.assertIsNone(metrics(score([], [], ["age_min"])["posts"])["recall"])

    def test_unverified_or_ambiguous(self):
        with self.assertRaises(ValueError):
            evaluate([{"expected_posts": []}], None, None)
        with self.assertRaises(ValueError):
            score([{"post_name": "A"}]*2, [], ["age_min"])


class SafetyTests(SimpleTestCase):
    def test_unresolved_scraped_requirements(self):
        notice = NotificationInput(age_cutoff_date=date(2026, 1, 1), last_date=date(2026, 9, 1),
                                   ingested_by="scraper")
        post = PostInput(notification=notice, confidence="high", required_degree="B.E.",
                         age_min=18, age_max=30)
        candidate = ProfileInput(dob=date(2000, 1, 1), category="General", degree="B.E.")

        def decide(p):
            return Evaluator().evaluate(candidate, p, today=date(2026, 1, 1))

        self.assertEqual(decide(post).verdict, "check")
        reviewed = {k: "NO_RESTRICTION" for k in OPTIONAL_REQUIREMENTS}
        self.assertEqual(decide(replace(post, requirement_states=reviewed)).verdict, "eligible")
        for key in reviewed:
            for state in ("UNKNOWN", "REQUIRED"):
                self.assertEqual(decide(replace(post, requirement_states={**reviewed, key: state})).verdict,
                                 "check")
        self.assertEqual(decide(replace(post, age_min=29)).verdict, "not_eligible")

    def test_scopes_and_corrections(self):
        rows = extract_scoped_posts(
            "Post Name: Accounts Officer\nExperience: 5 years\n"
            "Post Name: Junior Assistant\nQualification: Graduation"
        )
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0].experience)
        self.assertIsNone(rows[1].experience)
        self.assertTrue(all(row.needs_review for row in rows))
        for label in ("Corrigendum to the age cut-off date", "Withdrawal of post", "Addenda"):
            self.assertEqual(classify_document_type(label), "corrigendum")
        self.assertEqual(classify_document_type("Final marks and result"), "result")
        for value in ("1 July 2026", "2026-07-01", "01/07/2026"):
            self.assertEqual(scoped_cutoff("Age as on " + value), date(2026, 7, 1))
        self.assertIsNone(scoped_cutoff("Age as on 1 July 2026. Age as on 1 May 2026."))

    def test_ocr_only_fills_sparse_pages_and_never_publishes(self):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((30, 50), "Recruitment")
            doc.new_page().insert_text((30, 50), "Page 2")
            data = doc.tobytes()
        with patch("recruitment.ingestion.hybrid.pinned", return_value=None):
            result = analyze(data, ocr=lambda _: [("Age limit 18 to 30 years", [0, 0, 20, 20])],
                             max_ocr=1, table_pages=[])
            self.assertTrue(result["review_required"])
            self.assertEqual(result["evidence"][0]["method"], "ocr")
            self.assertIn([2, "ocr_required"], result["issues"])
            self.assertIsNone(analyze(data, title="Corrigendum", table_pages=[])["draft"])

class ManifestTests(SimpleTestCase):
    def test_actual_predictions_drive_score_and_reject_leakage(self):
        import hashlib
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from scripts.evaluate_golden_set import predict_generic

        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with pymupdf.open() as doc:
                doc.new_page().insert_text((30, 50), "Post Name: Junior Engineer\nVacancies: 42")
                raw = doc.tobytes()
            (root / "test.pdf").write_bytes(raw)
            row = dict(pdf_file="test.pdf", sha256=hashlib.sha256(raw).hexdigest(),
                       category="SSC", split="development", family="exam-2026", approved=True,
                       reviewers=["first", "second"], fields=["vacancies"],
                       expected_posts=[dict(post_name="Junior Engineer", vacancies=41)])
            result = evaluate([row], root, predict_generic)["development/SSC"]
            self.assertEqual(result["posts"]["f1"], 1)
            self.assertEqual(result["vacancies"]["fp"], 1)
            self.assertEqual(result["vacancies"]["fn"], 1)
            for other in (row, dict(row, split="holdout"), dict(row, sha256="bad"),
                          dict(row, reviewers=["first", "FIRST"])):
                with self.assertRaises(ValueError):
                    evaluate([row, other], root, predict_generic)

    def test_unknown_amendment_cannot_modify_parent(self):
        from recruitment.ingestion.amendments import deadline_patch
        from recruitment.ingestion.http import IngestionError

        with self.assertRaises(IngestionError):
            deadline_patch(b"first", b"unrelated")


class BenchmarkRegressions(SimpleTestCase):
    def test_disputed_cells_against_enumerated_allocations(self):
        from eligibility.core_rosters import ZONES, gst_disputes
        from scripts.check_appsc_grids import gst_alternatives

        oc = [1, 6, 1, 2, 0, 4, 0, 0, 1, 3, 1, 2]
        sc = [0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0]
        totals = [1, 11, 1, 4, 1, 10, 0, 0, 1, 6, 1, 4]
        units = {z: {} for z in ZONES}
        for i, total in enumerate(totals):
            units[ZONES[i // 2]][("open", "local")[i % 2]] = {
                "OC": oc[i], "SC-II": sc[i], "other": total - oc[i] - sc[i]}
        result = gst_alternatives(oc, sc)
        self.assertEqual(result["subtotal_solutions"], 15)
        expected = {(r["zone"], r["kind"], r["community"]) for r in result["availability_conflicts"]}
        self.assertEqual(len(expected), 9)
        actual = {(zone, kind, group) for zone, rows in gst_disputes(units).items()
                  for kind, groups in rows.items() for group in groups}
        self.assertEqual(actual, expected)

    def test_new_field_contexts(self):
        from recruitment.ingestion.extractor import scoped_evidence

        facts = scoped_evidence([
            "Date of Publication 06/01/2025 Opening Date & time of online registration of Applications "
            "07/01/2025 Closing Date & Time for online submission of Applications 06/02/2025",
            "Date of Publication 01/01/2020 Payment of fees 08/02/2025",
            "for a total of 17 (15 Fresh + 2 Carry forwarded) vacancies in the scale of pay",
            "for a total of 17 (14 Fresh + 2 Carry forwarded) vacancies in the scale of pay",
            "must have attained the age of 21 years and must not have attained the age of 32 years "
            "on the first day of the month of January of the year in which the Examination is to be held "
            "[i.e. as on 1st January,2023]",
        ])
        self.assertCountEqual([(f["field"], f["value"]) for f in facts], [
            ("notification_date", "2025-01-06"), ("application_open", "2025-01-07"),
            ("application_close", "2025-02-06"), ("vacancy_total", 17),
            ("age_minimum", 21), ("age_below", 32),
        ])

    def test_intake_summary_is_not_a_post_allocation(self):
        from recruitment.ingestion.extractor import scoped_evidence

        facts = scoped_evidence([
            "for a total of 08(5 + 3 CF) vacancies in the scale of pay",
            "for a total of 08(4 + 3 CF) vacancies in the scale of pay",
            "Age (as on 01.01.2026) Total Vacancies Various Posts in Level 1 of 7th CPC Pay Matrix "
            "18000 As per Annexure A 18-33 Years 22195 Railway Zone-wise",
        ])
        self.assertEqual([(f["page"], f["value"]) for f in facts if f["field"] == "vacancy_total"],
                         [(1, 8), (3, 22195)])
        self.assertIn("Level 1", facts[-1]["scope"])

    def test_distinguish_exclusive_age_and_post_exception(self):
        from recruitment.ingestion.extractor import scoped_evidence

        facts = scoped_evidence([
            "must not have attained the age of 32 years as on 1st August, 2020. "
            "However, for Junior Time Scale Posts in Central Health Services "
            "the upper age limit must not exceed 35",
        ])
        self.assertEqual([(f["field"], f["value"]) for f in facts],
                         [("age_below", 32), ("age_exception_max", 35)])
        self.assertEqual(facts[1]["scope"], "Junior Time Scale Posts in Central Health Services")

    def test_dash_registration_window_and_railway_fee_cutoff(self):
        from recruitment.ingestion.extractor import scoped_evidence

        facts = scoped_evidence([
            "On-line registration by candidates 01.11.2022- 21.11.2022",
            "Closing date & time of online submission of Applications 02.03.2026 "
            "Last date for Application fee payment 04.03.2026",
            "Payment of Application Fees 01.11.2022- 23.11.2022",
        ])
        self.assertEqual([f["value"] for f in facts], ["2022-11-21", "2026-03-02"])

    def test_age_evidence_keeps_grade_and_ignores_unrelated_limits(self):
        from recruitment.ingestion.extractor import scoped_evidence

        facts = scoped_evidence([
            "Stenographer Grade ‘C’: 18 to 30 years Stenographer Grade ‘D’: 18 to 27 years",
            "AGE (AS ON 01.08.2023): Minimum: 20 years Maximum: 30 years",
            "candidates within the age group of 18 - 42 years",
            "Experience Minimum: 20 years Maximum: 30 years",
            "Stenographer Grade D: 30 to 18 years",
        ])
        self.assertEqual([(f["page"], f["value"]["maximum"]) for f in facts],
                         [(1, 30), (1, 27), (2, 30), (3, 42)])
        self.assertEqual([f["value"]["scope"] for f in facts[:2]],
                         ["Stenographer Grade ‘C’", "Stenographer Grade ‘D’"])

    def test_application_and_gazette_evidence_remain_distinct(self):
        from recruitment.ingestion.extractor import scoped_evidence

        facts = scoped_evidence([
            "Apply online through Website https://psc.ap.gov.in The application can be "
            "submitted from 26/10/2022 to 15/11/2022 (Note: 14/11/2022 is the last date for payment)",
            "MINISTRY OF RAILWAYS (RAILWAY BOARD) New Delhi, the 9th October, 2024",
            "New Delhi, the 10th October, 2024",
        ])
        self.assertEqual([(f["field"], f["value"]) for f in facts],
                         [("application_close", "2022-11-15"), ("notification_date", "2024-10-09")])

    def test_gazette_and_railway_dates_are_separate(self):
        from recruitment.ingestion.extractor import scoped_evidence

        pages = ["NOTIFICATION New Delhi, the 2nd December, 2026",
                 "Closing date & time of online Applications Submission 14.08.2026 "
                 "Last date for application fee payment 16.08.2026",
                 "Closing date for Submission of Online Application 06.11.2026",
                 "NOTIFICATION New Delhi, the 31st February, 2026"]
        self.assertEqual([(f["page"], f["field"], f["value"]) for f in scoped_evidence(pages)], [
            (1, "notification_date", "2026-12-02"),
            (2, "application_close", "2026-08-14"),
            (3, "application_close", "2026-11-06"),
        ])

    def test_complete_distinct_inventory(self):
        from scripts.benchmark_notifications import manifest

        rows = manifest()
        self.assertEqual(sum(int(r["pages"]) for r in rows), 3772)
        self.assertEqual(sum(bool(r["printed_close_p1"]) for r in rows), 31)
        self.assertEqual(sum(r["target"] == "supporting" for r in rows), 43)

    def test_ministry_mention_is_not_an_issuer(self):
        from recruitment.ingestion.classifier import supporting_kind

        self.assertIsNone(supporting_kind(["GAZETTE. Medical examination. Posts in the "
                                           "Ministry of Railways as per recruitment rules."]))
        for value, expected in (
            ("GAZETTE MINISTRY OF RAILWAYS (Railway Board) NOTIFICATION Recruitment Rules", "service_rules"),
            ("CEN 09/2025 Frequently Asked Questions", "faq"),
            ("S. No. Name of Dept. Post SC ST OBC EWS UR Total", "vacancy_table"),
            ("Office address\nCancellation Notice for post 1", "corrigendum"),
        ):
            self.assertEqual(supporting_kind([value]), expected)

    def test_application_deadline_and_age_exceptions(self):
        from recruitment.ingestion.extractor import scoped_evidence

        page = ("Online registration of Application by the Candidates 01.09.2026 to 21.09.2026\n"
                "Fee payment to 22.09.2026. Age limit for all posts except SI(FIRE) is 20-25 years. "
                "Age limit for SI(FIRE) is 18-30 years.")
        self.assertEqual(scoped_evidence(["Apply online through Website https://psc.ap.gov.in. "
                                          "from 16/10/2026 to 05/11/2026"])[0]["value"], "2026-11-05")
        facts = scoped_evidence([page])
        self.assertEqual([f["value"] for f in facts], [
            "2026-09-21", dict(minimum=20, maximum=25, scope="all posts except SI(FIRE)"),
            dict(minimum=18, maximum=30, scope="SI(FIRE)"),
        ])
        for fact in facts:
            self.assertTrue(" ".join(page.split()).startswith(fact["quote"], fact["normalized_offset"]))

    def test_embedded_form_feed_keeps_physical_page_count(self):
        from recruitment.ingestion.pdf import extract_text

        with pymupdf.open() as doc:
            doc.new_page().insert_text((40, 40), "Text")
            data = doc.tobytes()
        with patch.object(pymupdf.Page, "get_text", return_value="Part 1\fPart 2"):
            self.assertEqual(extract_text(data, preserve_pages=True), "Part 1 Part 2")
