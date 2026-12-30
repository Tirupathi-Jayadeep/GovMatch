from datetime import date
from unittest.mock import patch

from django.test import SimpleTestCase

from eligibility.core_audit import audit
from eligibility.core_checks import Facts, railway_checks
from eligibility.core_rosters import screen
from recruitment.ingestion import railway_annexures as rail
from recruitment.ingestion.http import IngestionError
from scripts.reconcile_railway_annexures import REVIEW, official_rows


def receipt(cen):
    boards = {}
    for (number, name), posts in official_rows(REVIEW).items():
        if number != cen:
            continue
        row = boards[name] = {"posts": {}}
        for (post, unit), values in posts.items():
            row["posts"].setdefault(post, {})[unit] = values
            for key, value in values.items():
                row[key] = row.get(key, 0) + value
    return dict(boards=boards, url=rail.url(cen), sha256=rail.EDITIONS[cen][1], status="verified_original")


class OfficialAnnexureTests(SimpleTestCase):
    @patch("eligibility.core_audit.Notification.objects.filter")
    def test_changed_annexure_cannot_fall_back_to_original_faq(self, query):
        from recruitment.ingestion import railway_faq

        query.return_value.select_related.return_value.order_by.return_value.iterator.return_value = []
        cen = "05/2026"
        filename, digest, _, closing, _ = railway_faq.EDITIONS[cen]
        faq = {"status": "verified_original", "sha256": digest, "original_close_ist": closing + "T23:59:00",
               "url": f"https://{railway_faq.HOST}/assets/forms/{filename}"}
        data = {"Railway": {"supporting_faqs": {cen: faq}, "annexures": {cen: {"status": "changed"}}}}
        result = audit(data, details=True)
        self.assertNotIn("CEN-" + cen, result["roles"])
        self.assertEqual(result["failures"], [{"cen": cen, "reason": "annexure_unverified"}])

    def test_every_original_post_unit_and_vertical_category(self):
        checked = 0
        for cen in rail.EDITIONS:
            roster = rail.verified_roster(cen, receipt(cen))
            for board, unit in roster["units"].items():
                for post, railways in unit["posts"].items():
                    for railway, row in railways.items():
                        for category in ("UR", "SC", "ST", "OBC", "EWS"):
                            f = Facts(category=category, roster_unit=board, railway_post=int(post),
                                      railway_unit=railway)
                            result = screen(roster, f, "Railway")
                            checked += 1
                            field = ("open competition seats reported" if category == "UR" else
                                     "claimed vertical category seats reported")
                            self.assertIs(result[field], row[category] > 0)
        self.assertEqual(checked, 2080)

    def test_all_originals_and_changed_receipts(self):
        for cen in rail.EDITIONS:
            entry = receipt(cen)
            roster = rail.verified_roster(cen, entry)
            self.assertEqual(len(roster["units"]), rail.EDITIONS[cen][5])
            self.assertEqual(roster["total"], rail.EDITIONS[cen][6])
            self.assertIsNone(rail.verified_roster(cen, dict(entry, status="changed")))
            self.assertIsNone(rail.verified_roster(cen, dict(entry, url=entry["url"] + ".bak")))
            next(iter(entry["boards"].values()))["UR"] += 1
            self.assertIsNone(rail.verified_roster(cen, entry))
        self.assertIsNone(rail.verified_roster("04/2026", {}))

    def test_replacement_not_parsed(self):
        with patch.object(rail, "download_pdf", return_value=b"new"), patch.object(rail, "read_pages") as read:
            results = rail.observe()
        self.assertEqual({r["status"] for r in results.values()}, {"changed"})
        read.assert_not_called()

    def test_merged_post_number_and_column_checks(self):
        text = "1 NURSING SUPERINTENDENT 7 ECR 4 1 7 SER 1 1 RRB RANCHI TOTAL 5 2"
        fields = ["UR", "SC"]
        totals = {"RANCHI": {"UR": 5, "SC": 2}}
        rows = rail.post_rows(text, r"(\d+ \d+)", fields, totals)
        self.assertEqual(rows["RANCHI"]["1"]["SER"], {"UR": 1, "SC": 1})
        with self.assertRaises(IngestionError):
            rail.post_rows(text.replace("SER 1", "SER 2"), r"(\d+ \d+)", fields, totals)

    def test_ranchi_backlog_separate_from_community_seats(self):
        roster = rail.verified_roster("05/2026", receipt("05/2026"))
        for post, unit, expected in [(1, "SER", True), (1, "ECR", True), (5, "SER", False), (5, "ECR", True)]:
            f = Facts(category="SC", roster_unit="RANCHI", railway_post=post, railway_unit=unit)
            checks = screen(roster, f, "Railway")
            self.assertIs(checks.get("claimed vertical category seats reported"), expected)
        f = Facts(category="OBC", roster_unit="RANCHI", railway_post=1, railway_unit="SER", claim_pwbd=True)
        checks = screen(roster, f, "Railway")
        self.assertFalse(checks["claimed vertical category seats reported"])
        self.assertTrue(checks["original PwBD allocation"])
        roster["units"]["RANCHI"]["posts"]["1"]["SER"]["backlog_LD"] = 0
        self.assertIn("resolve printed SER nursing allocation", screen(roster, f, "Railway"))

    def test_undergraduate_proof_and_boundaries(self):
        for dob, proof, expected in [(date(1992, 1, 2), True, True), (date(1992, 1, 1), True, False),
                                     (date(1992, 1, 2), None, None)]:
            f = Facts(dob=dob, category="SC", class12=True, class12_percent=49,
                      category_certificate=proof, certificate_issued=date(2026, 11, 13), roster_confirmed=True)
            result = railway_checks("07/2026", "2026-11-13", f, detailed=True)
            self.assertIs(result["category DOB window on confirmed reserved post"], expected)
            self.assertIs(result["50 percent aggregate or documented exemption"], proof)

    def test_post_specific_qualification(self):
        for cen, post, facts, key, expected in [
            ("05/2026", 5, {"pharm_d": True, "pharmacy_act_registered": False}, "Pharmacist", False),
            ("05/2026", 1, {"bsc_nursing": True}, "Nursing Superintendent", True),
            ("09/2026", 6, {"psychology_masters_percent": 49.9}, "Scientific Assistant", False),
            ("09/2026", 1, {"serving_railway_months": 60, "law_degree": True}, "Chief Law Assistant", True),
        ]:
            f = Facts(railway_post=post, railway_education=facts)
            result = railway_checks(cen, rail.EDITIONS[cen][4], f, detailed=True)
            self.assertIs(result[key + " qualification route"], expected)

    def test_disputed_ap_split_never_becomes_zero(self):
        roster = {"zone_rows": {"III": {"open": {"SC-II": 1, "BC-A": 1}}},
                  "disputed": ["OC", "SC-II"]}
        for claim, group, expected in [("SC", "SC-II", None), ("BC", "BC-A", True)]:
            f = Facts(category=claim, ap_subgroup=group, roster_unit="III", local_claim=False)
            result = screen(roster, f, "APPSC")
            self.assertIsNone(result["open competition seats reported"])
            self.assertIs(result["claimed vertical category seats reported"], expected)
