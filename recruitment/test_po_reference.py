from datetime import date
from unittest.mock import patch

from django.test import SimpleTestCase

from eligibility.core_audit import PO, audit
from eligibility.core_checks import Facts, po_checks
from eligibility.core_rosters import indexed
from scripts.reconcile_railway_annexures import reconcile


class OriginalEvidenceTests(SimpleTestCase):
    def test_inclusive_birth_window(self):
        for dob, expected in ((date(1996, 4, 1), False), (date(1996, 4, 2), True),
                              (date(2005, 4, 1), True), (date(2005, 4, 2), False)):
            self.assertIs(po_checks(Facts(dob=dob))["base DOB 1996-04-02 through 2005-04-01"], expected)

    def test_attempts_include_single_exam_without_prelims(self):
        for count, expected in ((4, True), (5, False), (None, None)):
            f = Facts(category="UR", po_main_appearances=count, po_single_exam_appearances=1)
            self.assertIs(po_checks(f)["prior qualifying appearances below 6"], expected)

    def test_obc_needs_timely_certificate(self):
        for day, expected in ((1, False), (2, None)):
            f = Facts(category="OBC", central_list=True, non_creamy=True, category_certificate=True,
                      certificate_issued=date(2026, 10, day), po_interview_date=date(2026, 10, 1),
                      po_main_appearances=9, po_single_exam_appearances=0)
            self.assertIs(po_checks(f)["prior qualifying appearances below 9"], expected)

    def test_age_concessions_are_alternatives(self):
        f = Facts(category="ST", category_certificate=True, dob=date(1981, 4, 2),
                  disability_certificate=True, claim_pwbd=True, disability_percent=40,
                  disability_issued=date(2026, 7, 8), military_route="commissioned",
                  eligible_service_months=60, military_release_qualifies=True)
        result = po_checks(f)
        self.assertTrue(result["separate category DOB relief 15 years"])
        self.assertFalse(result["separate military DOB relief 5 years"])
        self.assertTrue(result["unrestricted PO appearances with category proof"])
        late = f.model_copy(update={"disability_issued": date(2026, 7, 9)})
        self.assertIsNone(po_checks(late)["separate category DOB relief 15 years"])

    def test_professional_alternative_does_not_remove_cutoff(self):
        result = po_checks(Facts(graduate=False, ca=True, qualification_date=date(2026, 10, 1)))
        self.assertTrue(result["recognised graduation or accepted professional equivalent"])
        self.assertFalse(result["result proof by 2026-09-30 including provisional applicants"])

    def test_reservation_is_included_in_total(self):
        data = indexed(PO)
        self.assertEqual(sum(data["vertical"].values()), 1500)
        self.assertEqual(sum(data["included_backlog"].values()), 54)
        self.assertEqual(sum(data["pwbd_breakdown"].values()), data["horizontal"]["PwBD"])

    @patch("eligibility.core_audit.Notification.objects.filter")
    def test_reference_never_upgrades_the_daily_receipt(self, query):
        query.return_value.select_related.return_value.order_by.return_value.iterator.return_value = []
        daily = audit({})
        detail = audit({}, {PO: Facts(category="SC")}, details=True)
        self.assertEqual(detail["counts"], daily["counts"])
        row = detail["roles"][PO]
        self.assertFalse(row["registration_verified"])
        self.assertTrue(row["review_required"])
        self.assertFalse(row["included_in_daily_counts"])
        self.assertIsNone(row["checks"]["unrestricted PO appearances with category proof"])

    def test_railway_research_stays_outside_decisions(self):
        data = reconcile()
        self.assertFalse(data["candidate_use"])
        self.assertEqual(data["je_revision_delta"], 494)
        steps = data["je_unverified_steps"]
        self.assertEqual((steps["original_to_intermediate"], steps["intermediate_to_revision"]), (36, 458))
        self.assertFalse(steps["board_allocation_verified"])
        self.assertEqual(sum(steps["second_step_board_changes"].values()), 458)
        self.assertEqual(steps["mentioned_without_change"], [])
        self.assertEqual(steps["unexpected_board_changes"], ["BENGALURU"])
        self.assertEqual(steps["second_step_category_changes"]["BENGALURU"],
                         {"UR": 0, "SC": 0, "ST": 0, "OBC": 1, "EWS": -1})
        self.assertEqual(data["issues"], [])
        self.assertIsNone(indexed("CEN-05/2026"))
