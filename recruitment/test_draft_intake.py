from datetime import date
from unittest.mock import patch

import pymupdf
from django.test import SimpleTestCase, override_settings

from recruitment.ingestion.classifier import classify_document_type
from recruitment.ingestion.core_evidence import PLACEHOLDER
from recruitment.ingestion.extractor import extract_scoped_posts
from recruitment.ingestion.persistence import prepare_item
from recruitment.ingestion.scrapers.base import ScrapedItem
from recruitment.test_ingestion import document


class IntakeTests(SimpleTestCase):
    def prepare(self, content):
        url = "https://ssc.gov.in/unseen.pdf"
        return prepare_item(ScrapedItem("SSC recruitment", url, "SSC_BOARD", pdf_url=url), content)

    def test_unseen_role_and_deadline(self):
        notice, posts = self.prepare(document(
            "Post: Junior Engineer\nAge: 18-30 years\nQualification: Diploma\nLast date: 30/09/2027"))
        post, = posts
        self.assertEqual((post.post_name, post.required_degree, post.age_min, post.age_max),
                         ("Junior Engineer", "Diploma", 18, 30))
        self.assertEqual((notice.last_date, notice.review_state), (date(2027, 9, 30), "pending"))
        self.assertEqual((post.source_page, post.confidence, post.needs_review), (1, "low", True))
        self.assertIn(post.source_clause, notice.raw_text)

    def test_sentences(self):
        def draft(sentence):
            return extract_scoped_posts("Post Name: Technician\n" + sentence)[0]

        for text, bounds in [
            ("Minimum 20 years and maximum 30 years", (20, 30)),
            ("Not below 21… not above 35 years", (21, 35)),
            ("आयु सीमा: १८ से ३० वर्ष", (18, 30)),
            ("न्यूनतम आयु 21 वर्ष और अधिकतम आयु 32 वर्ष", (21, 32)),
        ]:
            row = draft(text)
            self.assertEqual((row.age_min, row.age_max), bounds)
        self.assertIsNone(draft("Advertisement for post 12/2026").vacancies)
        self.assertEqual(draft("Bachelor's degree; M.Sc. desirable").required_degree, "Bachelor's Degree")
        self.assertFalse(extract_scoped_posts("How to apply for the post"))
        row = draft("B.Sc. OR B.Tech OR Diploma\n60% marks (55% for SC/ST)")
        self.assertIsNone(row.required_degree)
        self.assertEqual([r["label"] for r in row.pathways["routes"]], ["B.Sc.", "B.E./B.Tech", "Diploma"])
        self.assertEqual(row.min_percentage, 60)
        self.assertEqual(row.pathways["marks"], {"general": 60, "sc": 55, "st": 55})
        self.assertIn("SC/ST marks 55%", row.pathways["common"])

    def test_ambiguous_title_and_supporting_documents(self):
        for label in ("Recruitment notification - results will be declared later", "Marks and Spencer"):
            self.assertEqual(classify_document_type(label), "unsure")
        for label in ("FAQ", "Corrigendum", "Withdrawal notice"):
            _, posts = self.prepare(document(label + "\nPost: Technician\nAge: 18-30 years"))
            self.assertEqual(posts[0].post_name, PLACEHOLDER)

    def test_table_and_conflicting_deadlines(self):
        _, rows = self.prepare(document(
            "Post | Age | Vacancies | Qualification\nClerk | 18-25 | 12 | Diploma\n"
            "Engineer | 21-32 | 2 | B.Tech"))
        self.assertEqual([(r.post_name, r.age_max, r.vacancies, r.required_degree) for r in rows],
                         [("Clerk", 25, 12, "Diploma"), ("Engineer", 32, 2, "B.E./B.Tech")])
        notice, _ = self.prepare(document("Post: Officer\nAge: 18-30 years\nLast date: 01/03/2027\n"
                                          "Last date: 04/03/2027"))
        self.assertIsNone(notice.last_date)

    def test_physical_table_keeps_rows_and_native_citations(self):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            for x in (30, 170, 280, 390, 530):
                page.draw_line((x, 60), (x, 150))
            for y in (60, 90, 120, 150):
                page.draw_line((30, y), (530, y))
            for i, row in enumerate([("Post", "Age", "Vacancies", "Qualification"),
                                     ("Clerk", "18-27", "9", "Diploma"),
                                     ("Engineer", "21-35", "16", "B.Tech")]):
                for x, cell in zip((34, 174, 284, 394), row):
                    page.insert_text((x, 79+i*30), cell)
            notice, posts = self.prepare(pdf.tobytes())
        self.assertEqual([(p.post_name, p.age_max, p.vacancies) for p in posts],
                         [("Clerk", 27, 9), ("Engineer", 35, 16)])
        for post in posts:
            self.assertIn(post.source_clause, notice.raw_text)

    @override_settings(INGESTION_OCR=True)
    def test_ocr_is_bounded_and_separate_from_native_text(self):
        with pymupdf.open() as pdf:
            for _ in range(6):
                pdf.new_page()
            content = pdf.tobytes()
        with patch("recruitment.ingestion.ocr.recognize", side_effect=[
            [("Post: Clerk", []), ("Age: 20-30 years", [])], RuntimeError(), [], [], [],
        ]) as recognize:
            notice, rows = self.prepare(content)
        self.assertEqual(recognize.call_count, 5)
        self.assertIn("OCR", rows[0].description)
        self.assertFalse((notice.raw_text or "").strip())
        self.assertTrue(rows[0].needs_review)
