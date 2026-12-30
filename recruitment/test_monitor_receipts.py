from django.test import SimpleTestCase
import httpx

from recruitment.core import REGISTRY
from recruitment.ingestion.http import SafeHTTPClient, IngestionError
from recruitment.ingestion.ibps_xvi import CLERK, OFFICER, extract
from recruitment.ingestion import appsc_december, ibps_tables, railway_faq
from recruitment.ingestion import appsc_editions, ibps_prior, sbi_registration, supplements
from recruitment.management.commands.inspect_core_notice import inspect
from unittest.mock import patch
from recruitment.models import Notification
from scripts.daily_ingestion import category_receipts, listing_changes


class MonitoringTests(SimpleTestCase):
    def test_ibps_archive_label_does_not_create_a_revision(self):
        from recruitment.ingestion.persistence import same_ibps_listing

        fields = {"url": "https://www.ibps.in/example.pdf", "content_hash": "a" * 64}
        first = Notification(title="Updated vacancies", **fields)
        later = Notification(title="clerical-cadre-xvi · 23 Dec 2026 Updated vacancies", **fields)
        self.assertTrue(same_ibps_listing(first, later))
        later.title += " withdrawn"
        self.assertFalse(same_ibps_listing(first, later))
        later.title = first.title
        later.content_hash = "b" * 64
        self.assertFalse(same_ibps_listing(first, later))

    def test_royalty_inspector_new_year_and_experience_exception(self):
        digest = next(k for k, number in appsc_editions.EDITIONS.items() if number == 33)
        notice = Notification(content_hash=digest)
        pages = ["33/2026 24/12/2026 from 24/12/2026 to 18/01/2027 11:55 P.M. "
                 "01.07.2026 CZ-I 03 18-44 CZ-II 06 TOTAL 09",
                 "PARA-3: " + "Educational qualifications " * 12 +
                 "along with B.Sc. in Geology shall not be required to possess any practical experience "
                 "PARA-4: reservations", "", ""]
        post, = appsc_editions.stage(notice, pages)
        self.assertEqual(notice.last_date.isoformat(), "2027-01-18")
        self.assertEqual(notice.closing_time.isoformat(), "23:55:00")
        self.assertEqual(post.vacancies, 9)
        self.assertEqual(post.pathways["routes"][0]["years"], 2)
        self.assertNotIn("years", post.pathways["routes"][1])
        pages[1] = pages[1].replace("along with", "without")
        with self.assertRaises(IngestionError):
            appsc_editions.stage(notice, pages)

    def test_gazette_binding_and_edition_guard(self):
        from recruitment.ingestion import upsc_gazette

        for name, attachment, issued, url in upsc_gazette.RULES.values():
            self.assertEqual(upsc_gazette.match_listing(name, attachment, issued), url)
            self.assertIsNone(upsc_gazette.match_listing(name, "wrong.pdf", issued))
            with self.assertRaisesMessage(IngestionError, "gazette_edition_mismatch"):
                upsc_gazette.stage(Notification(url=url, content_hash="changed"), [])

    def test_registration_is_bound_to_number_and_registration_deadline(self):
        number = "CRPD/SCO/2026-27/32"
        html = f"""<title>Recruitment {number}</title><table>
            <tr><td>Commencement of online registration of application</td><td>30/11/2026</td></tr>
            <tr><td>Closure of registration of application</td><td>30/12/2026</td></tr>
            <tr><td>Closure for editing application details</td><td>31/12/2026</td></tr>
            </table>"""
        self.assertEqual(sbi_registration.registration(html, number)["closing"], "2026-12-30")
        with self.assertRaises(IngestionError):
            sbi_registration.registration(html, "CRPD/SCO/2026-27/31")
        with self.assertRaises(IngestionError):
            sbi_registration.registration(html.replace("30/12/2026", "29/11/2026"), number)

    def test_missing_edition_evidence_blocks_roles(self):
        for module in (appsc_editions, ibps_prior):
            for digest in module.EDITIONS:
                with self.assertRaises(IngestionError):
                    module.stage(Notification(content_hash=digest), [""] * 22)

    def test_revision_is_specific_to_source_and_hash(self):
        text = ["notified as 20-44, read as 18-44"]
        digest = supplements.APPSC_AGE
        self.assertIn("18–44", supplements.summary("APPSC", digest, text))
        self.assertIsNone(supplements.summary("SSC_BOARD", digest, text))
        self.assertIsNone(supplements.summary("APPSC", "different", text))
        with self.assertRaises(IngestionError):
            supplements.summary("APPSC", digest, ["notified as 20-44"])

    def test_ssc_summary_excludes_individual_regional_rows(self):
        digest = next(k for k, v in supplements.SSC_SEATS.items() if v == 8859)
        text = ("Customs Havaldar 0 0 0 0 3 3 A MTS (18-25yrs) 534 720 3172 1679 758 6863 "
                "B MTS (18-27yrs) 72 107 446 287 66 978 C Havaldar 87 120 448 237 126 1018")
        self.assertIn("8859", supplements.summary("SSC_BOARD", digest, ["", "", text]))
        with self.assertRaises(IngestionError):
            supplements.summary("SSC_BOARD", digest, ["", "", text.replace("978", "977")])

    def test_csss_relaxations_do_not_apply_to_other_service(self):
        csss = supplements.summary("SSC_BOARD", supplements.SSC_CSSS, [])
        self.assertIn("2018", csss)
        self.assertIn("2019", csss)
        self.assertIn("No deadline change", csss)
        armed_forces = supplements.summary("SSC_BOARD", supplements.SSC_SERVICE, [])
        self.assertNotIn("CSSS", armed_forces)

    def test_railway_changes_and_sbi_dates_require_positive_observations(self):
        def make(digest, closing, status):
            return {"sources": [], "categories": {
                "Railway": {"annexures": {"05/2026": {"url": "pdf", "status": status, "sha256": digest}}},
                "Banking": {"sbi_registrations": {"PO": {"url": "sbi", "status": "registration_only",
                                                         "closing": closing}}}}}
        original = make("a", "2026-07-08", "verified_original")
        changed = listing_changes(original, make("b", "2026-07-10", "changed"))
        self.assertEqual(changed["RRB_CEN"]["changed_annexures"]["05/2026"]["before"], "a")
        self.assertEqual(changed["SBI"]["changed_sbi_registrations"]["PO"]["after"], "2026-07-10")
        self.assertEqual(listing_changes(original, make("b", None, "unavailable")), {})

    def test_listing_changes_require_matching_exam_pages(self):
        def receipt(url, deadline):
            exam = {"official_page": url, "confirmed_listing_deadline_ist": deadline}
            return {"sources": [{"source": "UPSC_FEED", "listing_window": {
                "pages": {"active": "hash"}, "exams": {"CDS": exam}, "links": {url: []},
            }}]}

        old = receipt("one", "2026-12-22")
        changed = listing_changes(old, receipt("one", "2026-12-24"))["UPSC_FEED"]
        self.assertEqual(changed["changed_deadlines_ist"]["CDS"]["after"], "2026-12-24")
        other = listing_changes(old, receipt("two", "2026-12-24"))["UPSC_FEED"]
        self.assertEqual(other, {"new_document_links": ["two"], "changed_deadlines_ist": {}})

    def test_offline_evidence_is_never_credited_as_a_live_notice(self):
        from recruitment.test_ingestion import document

        for code in ("SBI", "UPSC_FEED", "RRB_CEN"):
            url = f"https://{REGISTRY[code].documents[0]}/notice.pdf"
            result = inspect(code, url, "Notice", document())
            self.assertTrue(result["review_only"])
            self.assertIn("origin not independently verified", result["provenance"])
            draft, = result["drafts"]
            self.assertEqual(draft["name"], "Junior Engineer")
            self.assertTrue(draft["needs_review"])
            self.assertEqual(draft["confidence"], "low")
            self.assertEqual(result["passages"]["age"][0]["page"], 1)
            with self.assertRaisesMessage(IngestionError, "unverified_document"):
                inspect(code, "https://ssc.gov.in/wrong.pdf", "Notice", document())

    def test_ibps_table_roles_are_bound_to_their_row(self):
        pages = [""] * 21
        pages[0] = "01.09.2026 to 21.09.2026"
        pages[6] = " ".join(f"{a} {b}" for _, _, a, b in ibps_tables.RURAL_AGES)
        for i, (page, marker, _, _) in enumerate(ibps_tables.RURAL_ROWS):
            pages[page-1] += f"{marker} requirement-{i} "
        pages[19] += " Note: i."
        n = Notification(content_hash=ibps_tables.RURAL)
        posts = ibps_tables.stage(n, pages)
        self.assertEqual(n.last_date.isoformat(), "2026-09-27")
        self.assertEqual(posts[-1].pathways["experience_cutoff"], "2026-09-21")
        self.assertEqual(posts[-1].pathways["qualification_cutoff"], "2026-09-21")
        self.assertEqual(len(posts), 10)
        for i, post in enumerate(posts):
            self.assertTrue(post.needs_review)
            self.assertIn(f"requirement-{i}", post.source_clause)
            self.assertEqual(post.source_clause.count("requirement-"), 1)
        self.assertEqual(posts[-1].pathways["routes"][0]["years"], 5)
        self.assertEqual(len(posts[5].pathways["routes"]), 2)
        pages[18] = pages[18].replace("Treasury Manager", "")
        with self.assertRaises(IngestionError):
            ibps_tables.stage(n, pages)

    def test_missing_source_and_failed_board_scan(self):
        rows = [{"source": code, "status": "success"} for code in REGISTRY if code != "SBI"]
        result = category_receipts(rows, {"ssc_watch": {"status": "failed"}})
        self.assertEqual(set(result), {"UPSC", "SSC", "Railway", "Banking", "APPSC"})
        self.assertEqual(result["Banking"]["status"], "partial")
        self.assertEqual(result["Banking"]["sources"]["SBI"]["status"], "missing")
        self.assertEqual(result["SSC"]["status"], "partial")
        self.assertEqual(result["Railway"]["status"], "success")
        self.assertTrue(all(c["status"] == "incomplete" for c in category_receipts([], {}).values()))

    def test_policy_before_documents(self):
        for host, policy, allowed in [
            ("bankofbaroda.bank.in", "User-agent: *\nDisallow: /*.pdf$", False),
            ("cms.upsc.gov.in", "<title>Page Not Found | UPSC</title>", True),
            ("cms.upsc.gov.in", "<title>Page Not Found | UPSC</title>captcha", False),
            ("rrb.indianrailways.gov.in", "<title>Page Not Found | UPSC</title>", False),
        ]:
            seen = []

            def handler(request):
                seen.append(request.url.path)
                return httpx.Response(200, text=policy)

            with SafeHTTPClient(transport=httpx.MockTransport(handler),
                                resolver=lambda *a, **kw: [(None, None, None, None, ("8.8.8.8",))],
                                pause=lambda x: None) as client:
                url = f"https://{host}/nested/file.pdf?v=1"
                if allowed:
                    client.get(url)
                else:
                    with self.assertRaisesMessage(IngestionError, "robots_denied"):
                        client.get(url)
                self.assertEqual(seen, ["/robots.txt", "/nested/file.pdf"] if allowed else ["/robots.txt"])

    def test_incomplete_originals_never_generate_roles(self):
        for digest in (CLERK, OFFICER, "unknown"):
            with self.assertRaises(IngestionError):
                extract(Notification(content_hash=digest), [""] * 16)

    def test_changed_railway_faq_never_inherits_original_dates(self):
        with patch.object(railway_faq, "download_pdf", return_value=b"changed"):
            result = railway_faq.observe()
        self.assertEqual(set(result), set(railway_faq.EDITIONS))
        for row in result.values():
            self.assertEqual(row["status"], "changed")
            self.assertNotIn("original_close_ist", row)

    def test_lecturer_zone_reconciliation(self):
        pages = ["31/12/2026 up to 11:55 P.M. ", "", ""] + [""] * 8
        for code in range(1, 32):
            name = "Lecturer in Telugu"
            counts = "03 03 06" if code <= 7 else "01" if code <= 17 else "01 - 02 02 01 01 07"
            if code == 31:
                counts = "01 10 01 02 01 02 17"
            pages[0] += f"{code:02} {name} {counts} "
            pages[2] += f"{code}. {name} Qualifications "
        n = Notification(content_hash=appsc_december.LECTURERS)
        drafts = appsc_december.stage(n, pages)
        self.assertEqual(len(drafts), 31)
        self.assertEqual(sum(p.vacancies for p in drafts), 160)
        self.assertTrue(all(p.needs_review for p in drafts))
        self.assertEqual(n.closing_time.minute, 55)
        pages[0] = pages[0].replace("03 03 06", "03 02 06", 1)
        with self.assertRaisesMessage(IngestionError, "appsc_lecturer_zones"):
            appsc_december.stage(n, pages)
