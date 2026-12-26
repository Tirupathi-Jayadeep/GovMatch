from datetime import date
from types import SimpleNamespace

from django.test import SimpleTestCase
from pydantic import ValidationError

from eligibility.core_audit import UPSC_AD, UPSC_LISTING, receipt_categories
from eligibility.core_checks import Facts, railway_checks, role_checks, sbi_checks, service_checks, upsc_selection
from eligibility.core_relief import ap_checks, bank_relief, ibps_education
from recruitment.ingestion import appsc_december, appsc_editions, core_evidence, ibps_xvi, upsc_gazette


class ClaimTests(SimpleTestCase):
    def test_railway_suitability_without_reserved_seat(self):
        facts = Facts(claim_pwbd=True, railway_disability="LD_OA", disability_certificate=True,
                      disability_issued=date(2026, 8, 15), roster_confirmed=True)
        checks = railway_checks("03/2026", "2026-08-14", facts)
        self.assertTrue(checks["locomotor category listed in FAQ"])
        self.assertFalse(checks["horizontal PwBD seat advertised"])
        self.assertFalse(checks["disability proof by original close"])
        self.assertNotIn("applicable reserved vacancy confirmed", checks)

    def test_railway_ntpc_age_does_not_transfer_to_station_master(self):
        f = Facts(graduate=True, dob=date(2009, 1, 1))
        key = "ministry base age 18–33 on 2027-01-01"
        self.assertTrue(railway_checks("06/2026", "2026-11-06", f)[key])
        self.assertNotIn(key, railway_checks("08/2026", "2026-11-25", f))

    def test_engineering_branches_and_amie_are_code_specific(self):
        digest = next(k for k, n in appsc_editions.EDITIONS.items() if n == 27)
        f = Facts(engineering_degree=True, engineering_branch="mechanical", amie_ab_branch="civil")
        for code, degree, amie in [("01", False, True), ("02", True, True), ("06", True, None),
                                   ("08", True, None)]:
            out = ap_checks(digest, SimpleNamespace(post_name=code), f, 33, 18, 44)
            self.assertIs(next(v for k, v in out.items() if k.startswith("engineering degree")), degree)
            self.assertIs(out.get("alternative AMIE A and B branch"), amie)

    def test_forensic_alternative_does_not_waive_practice(self):
        digest = next(k for k, n in appsc_editions.EDITIONS.items() if n == 38)
        f = Facts(medicine_degree=True, listed_science_bachelors=True, relevant_months=59)
        result = ap_checks(digest, SimpleNamespace(post_name="04"), f, 43, 18, 44)
        self.assertTrue(result["forensic science qualification route"])
        self.assertFalse(result["laboratory practice >= 60 months"])

    def test_sbi_apprentice_applies_one_explicit_row(self):
        from eligibility.core_checks import junior_associate_checks

        for day in (1, 2):
            f = Facts(category="SC", category_certificate=True, claim_pwbd=True,
                      disability_percent=40, disability_certificate=True,
                      sbi_apprentice_start=date(2022, 1, 1), sbi_successful_branch_year_by_close=True,
                      sbi_apprentice_certificate=True, dob=date(1982, 4, day))
            result = junior_associate_checks(f)
            self.assertIs(result["separate SBI apprentice DOB relief 16 years"], day == 2)
            self.assertFalse(result["conditional DOB 1983-04-02 through 2006-04-01"])

    def test_ibps_dob_boundaries(self):
        for born, expected in [(date(1985, 8, 1), False), (date(1985, 8, 2), True),
                               (date(2006, 8, 1), True), (date(2006, 8, 2), False)]:
            f = Facts(category="OBC", central_list=True, non_creamy=True, category_certificate=True,
                      claim_pwbd=True, disability_percent=40, disability_certificate=True, dob=born)
            checks = bank_relief(f, "1998-08-02", "2006-08-01")
            self.assertIs(checks["conditional DOB 1985-08-02 through 2006-08-01"], expected)
            self.assertIsNone(checks["applicable reserved vacancy confirmed"])

    def test_incomplete_proof_does_not_grant_relief(self):
        for value in (False, None):
            f = Facts(category="OBC", central_list=value, category_certificate=True,
                      non_creamy=True, dob=date(1995, 8, 2))
            result = bank_relief(f, "1998-08-02", "2006-08-01")
            self.assertIs(result["category evidence"], value)
            self.assertIsNone(result["conditional DOB 1995-08-02 through 2006-08-01"])

    def test_railway_certificate_and_threshold(self):
        for issue, expected in [(25, True), (26, False)]:
            f = Facts(category="SC", category_certificate=True, certificate_issued=date(2026, 11, issue),
                      claim_pwbd=True, disability_percent=39.99, disability_certificate=True)
            station = railway_checks("08/2026", "2026-11-25", f)
            self.assertIs(station["community evidence by original close"], expected)
            self.assertNotIn("benchmark disability evidence", station)
            self.assertFalse(railway_checks("09/2026", "2026-12-04", f)["benchmark disability evidence"])

    def test_railway_fee_is_not_reservation(self):
        f = Facts(category="EBC", category_certificate=True)
        self.assertFalse(railway_checks("04/2026", "2026-09-13", f)["category evidence"])

    def test_ssc_cadre_cannot_infer_relaxed_standard(self):
        result = service_checks("CSSS", Facts(cadre="CSSS", category="ST", category_certificate=True,
                                              roster_confirmed=True), set())
        self.assertIsNone(result["cadre authority decision on relaxed selection standard"])

    def test_ap_state_and_carried_seat(self):
        post = SimpleNamespace(post_name="09 · role")
        for origin, seat, extra, expected in [(False, True, 10, None), (True, False, 5, False),
                                              (True, True, 10, True)]:
            f = Facts(category="SC", category_certificate=True, ap_community=origin,
                      limited_sc_st_seat=True, roster_confirmed=seat, degree_subject="law")
            checks = ap_checks(core_evidence.GROUP, post, f, 54, 18, 44)
            self.assertIs(checks[f"community age ceiling +{extra}"], expected)
            self.assertFalse(checks["degree subject"])

    def test_ap_state_service_cap(self):
        f = Facts(ap_service="regular_state", eligible_service_months=120)
        result = ap_checks(core_evidence.GROUP, SimpleNamespace(post_name="10"), f, 50, 18, 44)
        self.assertFalse(result["separate service age concession"])

    def test_lecturer_mark_rule_needs_explicit_clause(self):
        post = SimpleNamespace(source_clause="55% M.Ed 50% M.A (Education)", description="")
        f = Facts(category="BC", ap_community=True, non_creamy=True, category_certificate=True,
                  academic_percent=50, professional_percent=44.99)
        self.assertNotIn("academic marks >= 50%", ap_checks(appsc_december.LECTURERS, post, f, 40, 18, 44))
        post.description = "5% relaxation"
        checks = ap_checks(appsc_december.LECTURERS, post, f, 40, 18, 44)
        self.assertTrue(checks["academic marks >= 50%"])
        self.assertFalse(checks["professional marks >= 45%"])

    def test_specialist_and_military_paths(self):
        for months, expected in [(179, False), (180, True)]:
            f = Facts(graduate=False, eligible_service_months=months, matriculate_ex_service=True,
                      ex_service_certificate=True, masters="Sanskrit", degree_english=True, degree_hindi=False)
            self.assertIs(ibps_education(ibps_xvi.CLERK, "CSA", f)["degree or matriculate military route"], expected)
            self.assertFalse(ibps_education("", "03 Rajbhasha Adhikari", f)["language degree route"])

    def test_upsc_ad_requires_matching_receipt(self):
        for source, valid in [(UPSC_LISTING, True), ("https://example.org/", False)]:
            row = {"source": "UPSC_FEED", "listing_window": {"links": {UPSC_AD: [source]}}, "status": "partial"}
            receipt = {"sources": [row], "categories": {"UPSC": {"indexed_ad": UPSC_AD}}}
            self.assertEqual("indexed_ad" in receipt_categories(receipt)["UPSC"], valid)
            self.assertEqual(receipt["categories"]["UPSC"]["indexed_ad"], UPSC_AD)

    def test_upsc_suitability_is_not_a_reserved_seat(self):
        f = Facts(category="SC", category_certificate=True, claim_pwbd=True, disability_percent=40,
                  disability_certificate=True, dob=date(1987, 2, 3))
        vet = upsc_selection(f, "26121602126")
        self.assertTrue(vet["SC ceiling 40"])
        self.assertFalse(vet["horizontal PwBD seat advertised"])
        psychology = upsc_selection(f, "26121601426")
        self.assertFalse(psychology["advertised vertical category"])
        self.assertTrue(psychology["horizontal PwBD seat advertised"])

    def test_cpl_and_engineering(self):
        notice = SimpleNamespace(content_hash=upsc_gazette.CDS, age_cutoff_date=None)
        post = SimpleNamespace(post_name="CDS · Air Force Academy", age_min=None, age_max=None,
                               pathways={"routes": [{}]})
        f = Facts(dob=date(2002, 1, 1), dgca_current_cpl=True, bachelor_engineering=True)
        checks = role_checks(notice, post, f, set())
        self.assertTrue(checks["commercial pilot licence exception"])
        self.assertTrue(checks["air degree route"])

    def test_sbi_certificate_date(self):
        for issue, expected in [(date(2026, 3, 31), False), (date(2026, 4, 1), True)]:
            self.assertIs(sbi_checks(Facts(category="OBC", certificate_issued=issue))[
                "OBC-NCL issue date from 2026-04-01"], expected)

    def test_fact_ranges(self):
        for data in ({"disability_percent": 101}, {"academic_percent": -1}, {"category_certificate": "yes"}):
            with self.assertRaises(ValidationError):
                Facts(**data)
