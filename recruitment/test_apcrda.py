"""Bounded APCRDA discovery regressions without external network or database access."""

from datetime import date, time
from unittest.mock import Mock, patch

from django.test import SimpleTestCase
import httpx

from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.scrapers.apcrda import APCRDAScraper


def row(number=12, pdf="notice.pdf", kind="Contract", end="28-Dec-2026 11:59 PM"):
    return f"""
    <tr><td>2</td><td>{kind}</td><td>Notification No -{number}/2026</td>
    <td>08-Dec-2026 12:00 AM</td><td>{end}</td>
    <td><a href="https://crda.ap.gov.in/apcrdacommuni/Media/APCRDADOCS/Careers/Notifications/{pdf}">View Document</a></td>
    <td><a href="https://crda.ap.gov.in/Careers/General/login">Click Here to apply</a></td></tr>
    """


def listing(*rows):
    return (
        """
    <table id="GrdJobOpeningList">
    <tr><th>S.No</th><th>Notification Type</th><th>Notification</th><th>Start Date</th>
    <th>End Date</th><th>Document</th><th>Application Link</th></tr>
    """
        + ("".join(rows) if rows else row())
        + "</table>"
    )


class APCRDATests(SimpleTestCase):
    def scrape(self, page, url=APCRDAScraper.notices_url):
        client = Mock(errors=[])
        client.get.return_value = httpx.Response(200, text=page, request=httpx.Request("GET", url))
        self.scraper = APCRDAScraper(client=client)
        return self.scraper.scrape()

    def test_listing_window_and_exclusions(self):
        items = self.scrape(listing(row(kind="Internship"), row(), row(13, "two.pdf")))
        self.assertEqual(self.scraper.window, {"rows": 3, "excluded": 1})
        self.assertEqual(self.scraper.errors, [])
        self.assertEqual(len(items), 2)
        self.assertIsNone(items[0].published_on)
        self.assertEqual(items[0].last_date, date(2026, 12, 28))
        self.assertEqual(items[0].closing_time, time(23, 59))
        self.assertTrue(items[1].title.endswith("13/2026"))
        self.assertTrue(items[1].pdf_url.endswith("/two.pdf"))
        self.assertEqual(items[1].url, items[1].pdf_url)
        self.assertEqual(items[0].apply_url, "https://crda.ap.gov.in/Careers/General/login")

    def test_incomplete_or_invalid_rows_do_not_hide_other_rows(self):
        for bad in [
            row(kind="Unknown"),
            row(pdf="other.html"),
            row(end="31-Feb-2027 11:59 PM"),
            row(end="01-Jan-2026 11:59 PM"),
            row().replace("crda.ap.gov.in", "ssc.gov.in"),
            row().replace("General/login", "General/unknown"),
            row(pdf="../unverified.pdf"),
        ]:
            with self.subTest(bad=bad):
                items = self.scrape(listing(bad, row(13, "two.pdf")))
                self.assertEqual(len(items), 1)
                self.assertEqual(self.scraper.errors, ["apcrda_unverified_row"])

    def test_conflicts_and_listing_changes(self):
        for other in [row(13), row(pdf="different.pdf")]:
            self.assertEqual(self.scrape(listing(row(), other)), [])
            self.assertIn("apcrda_conflicting_rows", self.scraper.errors)
        self.assertEqual(self.scrape(listing().replace("End Date", "Published")), [])
        self.assertIn("apcrda_listing_changed", self.scraper.errors)
        self.assertEqual(self.scrape(listing(), "https://ssc.gov.in/"), [])

    @patch("recruitment.ingestion.scrapers.apcrda.extract_text")
    def test_document_scope_and_deadline(self, extract):
        item = self.scrape(listing())[0]
        sample = "EMPLOYMENT NOTIFICATION No.12/2026\ndt.08.12.2026 to dt.28.12.2026."
        extract.return_value = sample
        self.scraper.validate_document(item, b"pdf")
        for text in [
            "",
            sample.replace("08.", "07."),
            sample.replace("12/2026", "13/2026"),
            sample.replace("28.", "23."),
            sample + " EMPLOYMENT NOTIFICATION No.13/2026",
        ]:
            extract.return_value = text
            with self.assertRaisesMessage(IngestionError, "apcrda_document_mismatch"):
                self.scraper.validate_document(item, b"pdf")
