from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from pydantic import ValidationError

from eligibility.core_checks import Facts, railway_checks, role_checks, sbi_checks, service_checks
from eligibility.core_checks import specialist_checks
from eligibility.core_audit import audit
from recruitment.ingestion import appsc_editions, core_evidence, supplements, upsc_gazette
from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.ssc_departmental import DIGEST, URL, stage
from recruitment.models import Notification, Post


class VerificationTests(SimpleTestCase):
    def test_security_rank_is_specific_to_grade(self):
        facts = Facts(security_rank="captain", relevant_months=72)
        self.assertTrue(specialist_checks(facts, "security-deputy")["qualifying military or paramilitary rank"])
        self.assertFalse(specialist_checks(facts, "security-manager")["qualifying military or paramilitary rank"])

    def test_fire_qualification_changes_the_duration(self):
        for route, years in [("listed_degree", 2), ("ife_graduate_or_nfsc_divisional_officer", 3)]:
            checks = specialist_checks(Facts(fire_route=route, relevant_months=24), "fire")
            self.assertEqual(checks[f"qualifying months >= {years*12}"], years == 2)

    def test_data_science_includes_nested_experience(self):
        checks = specialist_checks(Facts(relevant_months=36, specialist_months=24,
                                         model_development_months=11), "data-deputy")
        self.assertTrue(checks["qualifying months >= 36"])
        self.assertFalse(checks["model development months >= 12"])

    def test_ibps_printed_window_overrides_rounded_age(self):
        from recruitment.ingestion.ibps_xvi import CLERK, extract

        pages = [""] * 16
        pages[0] = "01.8.2026 to 21.08.2026"
        pages[5] = ("Minimum: 20 years Maximum: 28 years i.e. A candidate must have been "
                    "born not earlier than 02.08.1998 and not later than 01.08.2006")
        pages[14] = "As on 21.08.2026 A Degree (Graduation) Mark-sheet Army Special Certificate"
        pages[15] = "Rs. 175/- Rs. 850 /-"
        notice = Notification(content_hash=CLERK, last_date=date(2026, 8, 21),
                              age_cutoff_date=date(2026, 8, 1))
        post = extract(notice, pages)
        for day, expected in [(1, False), (2, True)]:
            result = role_checks(notice, post, Facts(dob=date(1998, 8, day)), set())
            self.assertIs(result["base DOB 1998-08-02 through 2006-08-01"], expected)

    def test_nda_wings_and_dates(self):
        n = Notification(content_hash=upsc_gazette.NDA)
        p = Post(post_name="NDA / NA · Navy", pathways={
            "dob_windows": {"base": ["2008-07-01", "2011-07-01"]}, "routes": [{}]})
        for dob, expected in ((date(2008, 6, 30), False), (date(2008, 7, 1), True),
                              (date(2011, 7, 1), True), (date(2011, 7, 2), False), (None, None)):
            checks = role_checks(n, p, Facts(dob=dob), set())
            self.assertIs(checks["base DOB 2008-07-01 through 2011-07-01"], expected)
            self.assertIsNone(checks["physics, chemistry and mathematics"])
        p.post_name = "NDA / NA · Army"
        self.assertNotIn("physics, chemistry and mathematics", role_checks(n, p, Facts(), set()))

    def test_cbi_service_months(self):
        n = Notification(content_hash=upsc_gazette.CBI)
        post = Post(pathways={"routes": [{"years": 4}, {"years": 4}]})
        for months in (47, 48):
            result = role_checks(n, post, Facts(relevant_months=months), set())
            self.assertEqual(result["qualifying months >= 48"], months == 48)
            self.assertIsNone(result["graduation"])

    def test_afhq_rejects_missing_correction_and_wrong_cadre(self):
        f = Facts(cadre="AFHQ", approved_months=36, competitive_entry=False)
        self.assertEqual(service_checks("AFHQ", f, set()), {"corrected service date": None})
        actual = service_checks("AFHQ", f, {supplements.SSC_SERVICE})
        self.assertTrue(actual["approved months >= 36 at 2026-07-01"])
        self.assertEqual(service_checks("CVC", f, set()), {"cadre": False})

    def test_csss_does_not_grant_maximum_relief(self):
        for year, months, interval in ((2018, 54, 67), (2019, 36, 49)):
            f = Facts(cadre="CSSS", competitive_entry=True, csss_direct_list=year,
                      result_months=interval, continuous_months=months - 1)
            result = service_checks("CSSS", f, {supplements.SSC_CSSS})
            self.assertFalse(result[f"continuous months >= {months}"])
            self.assertTrue(result[f"result interval months >= {interval}"])
            self.assertIsNone(result["individual relief and joining date"])

    def test_unseen_ssc_edition_cannot_generate_drafts(self):
        with self.assertRaises(IngestionError):
            stage(Notification(url=URL, content_hash="updated"), [""] * 39)
        with self.assertRaises(IngestionError):
            stage(Notification(url=URL, content_hash=DIGEST), [""] * 38)

    def test_railway_cutoff_and_lasik_are_not_universal(self):
        f = Facts(qualification_date=date(2026, 11, 26), lasik=True)
        checks = railway_checks("08/2026", "2026-11-25", f)
        self.assertFalse(checks["result by original close 2026-11-25"])
        self.assertFalse(checks["no LASIK for A2"])
        self.assertNotIn("no LASIK for A2", railway_checks("09/2026", "2026-12-04", f))

    def test_sbi_language_and_experience(self):
        f = Facts(masters="Hindi", degree_english=True, relevant_months=11)
        checks = sbi_checks(f)
        self.assertTrue(checks["master's language route"])
        self.assertFalse(checks["full-time qualifying translation months >= 12"])
        self.assertIsNone(checks["current primary edition and registration extension"])
        self.assertIsNone(sbi_checks(Facts(masters="Other"))["master's language route"])

    def test_group_correction_applies_only_with_evidence(self):
        n = Notification(content_hash=core_evidence.GROUP, age_cutoff_date=date(2026, 7, 1),
                         published_on=date(2026, 11, 10))
        p = Post(post_name="05 · role", age_min=20, age_max=44, pathways={"routes": [{}]})
        f = Facts(dob=date(2008, 7, 1))
        self.assertEqual(role_checks(n, p, f, set()), {"code 05 correction": None})
        self.assertTrue(role_checks(n, p, f, {supplements.APPSC_AGE})["base age 18–44 on 2026-07-01"])

    def test_royalty_exception_does_not_waive_bachelors(self):
        n = Notification(content_hash=next(k for k, v in appsc_editions.EDITIONS.items() if v == 33))
        for degree, expected in ((True, True), (False, False), (None, None)):
            f = Facts(bsc_geology=degree, qualifying_geology_masters=True, relevant_months=0)
            result = role_checks(n, Post(pathways={"routes": [{}]}), f, set())
            self.assertIs(result["geology degree plus experience or postgraduate waiver"], expected)

    def test_unknown_and_invalid_inputs_fail_closed(self):
        with self.assertRaises(ValidationError):
            Facts(relevant_months=-1)
        with self.assertRaises(ValidationError):
            Facts(graduate="yes")

    @patch("eligibility.core_audit.Notification.objects.filter")
    def test_bad_hash_and_changed_faq_are_not_credited(self, query):
        record = SimpleNamespace(pk=1, source=SimpleNamespace(code="SSC_BOARD"))
        query.return_value.select_related.return_value.order_by.return_value.iterator.return_value = [record]
        with patch("eligibility.core_audit.rebuild", side_effect=IngestionError("stored_digest_mismatch")):
            result = audit({"Railway": {"supporting_faqs": {"08/2026": {"status": "changed"}}}})
        self.assertEqual(result["counts"]["Railway"]["missing_faq"], 7)
        self.assertEqual(result["failures"][0]["reason"], "stored_digest_mismatch")
        self.assertTrue(result["review_required"])
