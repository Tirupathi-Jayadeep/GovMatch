from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings

from eligibility.models import DecisionVersion, EligibilityResult
from eligibility.core_rosters import gst_disputes
from eligibility.unattended import controls, decision_checks, seats, verify
from recruitment.core import REGISTRY
from recruitment.deadlines import ist_now
from recruitment.models import Notification, Post, Source
from recruitment.scope import CATEGORIES
from recruitment.ingestion.railway_annexures import observe_je
from scripts.daily_ingestion import listing_changes
from scripts.verify_daily_receipt import compare_disputes, disputed_cells, inspect_receipt


@override_settings(RECRUITMENT_SCOPE="core", EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class DailyVerificationTests(TestCase):
    def test_conflicting_upsc_publisher_links_withhold_indexed_ad(self):
        from eligibility.core_audit import UPSC_AD, UPSC_LISTING, receipt_categories
        from recruitment.ingestion.upsc_rss import URL, reconcile

        feed = {"status": "listing_only", "url": URL,
                "advertisements": {"Advertisement No. 16 - 2026": UPSC_AD}}
        ad = {"english": UPSC_AD}
        rows = [{"source": "UPSC_FEED", "status": "partial", "listing_window": {
            "links": {UPSC_AD: [UPSC_LISTING]}, "advertisements": {"16/2026": ad}}}]
        data = {"sources": rows, "categories": {"UPSC": {"rss": feed}}}
        self.assertEqual(reconcile(rows, feed)["matched"], ["16/2026"])
        self.assertEqual(receipt_categories(data)["UPSC"]["indexed_ad"], UPSC_AD)
        ad["english"] = UPSC_AD.replace("241226", "251226")
        self.assertEqual(reconcile(rows, feed)["conflicts"], ["16/2026"])
        self.assertNotIn("indexed_ad", receipt_categories(data)["UPSC"])

    @patch("recruitment.ingestion.core_evidence.read_pages")
    def test_sbi_po_alternate_requires_404_and_document_identity(self, read):
        from unittest.mock import MagicMock
        from recruitment.ingestion.http import IngestionError
        from recruitment.ingestion.sbi_registration import PO, PO_ALTERNATE, observe_po

        factory = MagicMock()
        client = factory.return_value.__enter__.return_value
        client.blocked = False
        response = MagicMock(status_code=200, url=PO_ALTERNATE, content=b"mock document")
        heading = f"STATE BANK OF INDIA PROBATIONARY OFFICERS {PO}"
        for text, status in ((heading, "requires_review"), (heading + " CRPD/PO/2025-26/01",
                                                            "identity_unconfirmed")):
            client.get.side_effect = [IngestionError("http_not_found"), response]
            read.return_value = [text], 1
            self.assertEqual(observe_po(factory)[1]["status"], status)
        for code in ("robots_denied", "access_denied", "retry_later", "robots_unavailable"):
            client.get.side_effect = [IngestionError(code)]
            self.assertEqual(len(observe_po(factory)), 1)

    @patch("recruitment.ingestion.railway_annexures.je_documents")
    @patch("recruitment.ingestion.railway_annexures.observe_je")
    def test_je_document_change_and_shared_host_denial(self, observe, issuers):
        from recruitment.ingestion.railway_annexures import EDITIONS
        from scripts.daily_ingestion import check_je

        issuers.return_value = {"detailed": {"status": "unavailable"}}
        schedules = {key: {"status": "verified_original"} for key in EDITIONS}
        schedules["05/2026"]["status"] = "robots_denied"
        self.assertTrue(check_je({"annexures": schedules}))
        observe.assert_not_called()
        schedules["05/2026"]["status"] = "changed"
        observe.return_value = {"status": "replacement_requires_review"}
        row = {"annexures": schedules}
        self.assertTrue(check_je(row))
        self.assertTrue(row["je_review_required"])
        issuers.return_value["detailed"]["status"] = "identity_unconfirmed"
        observe.return_value = {"status": "faq_only"}
        self.assertTrue(check_je({"annexures": schedules}))

    def test_same_count_different_reservation_claim_requires_review(self):
        now = datetime.now(timezone.utc)
        previous = (now - timedelta(hours=2)).isoformat()
        summaries = {k: {"allocation_checks": {"checked": 3}} for k in CATEGORIES}
        cell = {"category": "SC-II", "roster_unit": "III", "local_claim": True}
        summaries["APPSC"].update(unresolved_cells={"124/6": [cell]}, allocation_checks={"unresolved": 1})
        data = {"compared_with": previous, "finished_at": now.isoformat()}
        baseline = {"finished_at": previous, "dry_run": False,
                    "eligibility_evidence": {"failures": [], "unattended": summaries}}
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            archive = folder / (previous.replace(":", "-") + ".json")
            self.assertEqual(compare_disputes(folder, data, {})["status"], "baseline_unavailable")
            archive.write_text(json.dumps(baseline))
            self.assertEqual(compare_disputes(folder, data, disputed_cells(summaries))["unchanged"], 1)
            cell["local_claim"] = False
            comparison = compare_disputes(folder, data, disputed_cells(summaries))
            self.assertEqual(comparison["unchanged"], 0)
            self.assertTrue(comparison["no_longer_observed"][0]["cell"]["local_claim"])
            self.assertFalse(comparison["new"][0]["cell"]["local_claim"])
            summaries["APPSC"]["unresolved_cells"]["124/6"].append(cell.copy())
            with self.assertRaisesRegex(ValueError, "duplicate"):
                disputed_cells(summaries)

    def test_forest_errata_is_found_and_scoped_to_two_editions(self):
        from selectolax.lexbor import LexborHTMLParser
        from eligibility.core_checks import Facts, role_checks
        from recruitment.ingestion import appsc_editions, supplements
        from recruitment.ingestion.http import IngestionError
        from recruitment.ingestion.scrapers.core import APPSC

        scraper = APPSC()
        scraper.window, scraper.items = {"links": {}}, {}
        url = "https://psc.ap.gov.in/Documents/NotificationDocuments/Errata_FSO_FBO.pdf"
        scraper.collect(scraper.authority.updates[0], LexborHTMLParser(
            f'<div>Forest Errata (Published on 23/10/2026) <a href="{url}">Click Here</a></div>'
        ))
        self.assertEqual(scraper.items[url].published_on.isoformat(), "2026-10-23")
        correction = supplements.APPSC_FOREST_ERRATA
        with self.assertRaises(IngestionError):
            supplements.summary("APPSC", correction, ["Errata only"])
        for number in (16, 17, 18):
            digest = next(k for k, v in appsc_editions.EDITIONS.items() if v == number)
            notice = Notification(content_hash=digest)
            post = Post(pathways={"routes": []}, age_min=18, age_max=30)
            facts = Facts(ap_service="armed_forces")
            key = "separate service age concession"
            checks = role_checks(notice, post, facts, {correction})
            if number == 16:
                self.assertNotIn(key, checks)
            else:
                self.assertIs(checks[key], False)
                self.assertIsNone(role_checks(notice, post, facts, set())[key])

    def test_gst_only_invariant_availability_is_released(self):
        zones = ("I", "II", "III", "IV", "V", "VI")
        units = {}
        for i, zone in enumerate(zones):
            units[zone] = {
                "open": {"OC": (1, 1, 0, 0, 1, 1)[i], "SC-II": int(zone == "III")},
                "local": {"OC": (6, 2, 4, 0, 3, 2)[i], "SC-II": int(zone == "V"),
                          "other": (5, 2, 6, 0, 2, 2)[i]},
            }
        disputed = gst_disputes(units)
        self.assertEqual(disputed["III"]["open"], ["OC", "SC-II"])
        self.assertEqual(disputed["IV"], {"open": [], "local": []})
        self.assertEqual(disputed["I"]["local"], ["SC-II"])
        self.assertEqual(disputed["II"]["local"], ["OC", "SC-II"])
        roster = {"zone_rows": units, "disputed_by_zone": disputed}
        pending = []
        self.assertEqual(seats(roster, "APPSC", unresolved=pending), {"checked": 15, "unresolved": 9})
        self.assertEqual(len(pending), 9)

    def test_receipt_rejects_stale_mismatched_or_incomplete_runs(self):
        now = datetime.now(timezone.utc)
        summaries = {k: {"controls": control, "approved_open_posts": 0, "synthetic_previews": {},
                         "allocation_checks": {"checked": 1}} for k, control in controls().items()}
        data = {"finished_at": now.isoformat(), "dry_run": False, "failed": True,
                "categories": {k: {"status": "partial"} for k in CATEGORIES},
                "eligibility_evidence": {"unattended": summaries, "failures": []}}
        with TemporaryDirectory() as folder:
            path = Path(folder)/"daily-status.json"
            archive = path.parent/"daily-history"/(now.isoformat().replace(":", "-") + ".json")
            archive.parent.mkdir()
            archive.write_text(json.dumps(data))
            path.write_text(json.dumps(data))
            self.assertTrue(inspect_receipt(path, now=now)["daily_run_failed"])
            with self.assertRaisesRegex(ValueError, "Missing start"):
                inspect_receipt(path, now=now, since=now)
            start = now - timedelta(minutes=4)
            data["started_at"] = start.isoformat()
            archive.write_text(json.dumps(data))
            path.write_text(json.dumps(data))
            inspect_receipt(path, now=now, since=start, task_start=start)
            data["preflight_started_at"] = (start - timedelta(seconds=1)).isoformat()
            with self.assertRaisesRegex(ValueError, "Invalid preflight"):
                path.write_text(json.dumps(data))
                inspect_receipt(path, now=now, task_start=start)
            data["preflight_started_at"] = (start + timedelta(minutes=3)).isoformat()
            archive.write_text(json.dumps(data))
            path.write_text(json.dumps(data))
            receipt = inspect_receipt(path, now=now, task_start=start)
            self.assertEqual(receipt["preflight_started_at"], data["preflight_started_at"])
            data["manual_recovery_for"] = (start - timedelta(minutes=10)).isoformat()
            archive.write_text(json.dumps(data))
            path.write_text(json.dumps(data))
            self.assertEqual(inspect_receipt(path, now=now)["manual_recovery_for"], data["manual_recovery_for"])
            with self.assertRaisesRegex(ValueError, "Manual recovery"):
                inspect_receipt(path, now=now, task_start=start)
            del data["manual_recovery_for"]
            archive.write_text(json.dumps(data))
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "stale start"):
                inspect_receipt(path, now=now, since=start + timedelta(seconds=1))
            with self.assertRaisesRegex(ValueError, "scheduler start"):
                inspect_receipt(path, now=now, task_start=start - timedelta(minutes=3))
            with self.assertRaisesRegex(ValueError, "Stale"):
                inspect_receipt(path, now=now+timedelta(days=2))
            summaries["SSC"]["approved_open_posts"] = 1
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "Archive"):
                inspect_receipt(path, now=now)
            archive.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "SSC"):
                inspect_receipt(path, now=now)

    @patch("recruitment.ingestion.railway_annexures.download_pdf", return_value=b"replacement")
    def test_je_replacement_needs_review(self, download):
        self.assertEqual(observe_je()["status"], "replacement_requires_review")
        download.assert_called_once()

    def test_upsc_rss_changes_exclude_disappearing_links(self):
        def receipt(links):
            return {"sources": [], "categories": {"UPSC": {"rss": {
                "url": "https://cms.upsc.gov.in/rss-feed/", "status": "listing_only", "advertisements": links}}}}
        changed = listing_changes(receipt({"15": "a", "16": "b"}), receipt({"16": "c", "17": "d"}))
        self.assertEqual(changed["UPSC_FEED"]["new_or_replaced_rss_links"], {"16": "c", "17": "d"})

    def test_controls_cover_all_categories_and_cutoff(self):
        data = controls()
        self.assertEqual(set(data), set(CATEGORIES))
        for row in data.values():
            self.assertEqual(row, {"eligible": "eligible", "not_eligible": "not_eligible", "check": "check",
                                   "at_close": "not_eligible", "cancelled": "not_eligible"})

    def test_only_visible_approved_posts_are_compared_without_side_effects(self):
        now = ist_now()
        for code in ("UPSC_FEED", "SSC_BOARD", "RRB_CEN", "IBPS_CRP", "APPSC"):
            feed = REGISTRY[code]
            source, _ = Source.objects.get_or_create(code=code, defaults={
                "name": feed.category, "base_url": feed.listing, "notifications_url": feed.listing})
            for i, change in enumerate(({}, {"review_state": "pending"}, {"is_current": False},
                                        {"status": "cancelled"}, {"published_on": now.date()+timedelta(days=1)},
                                        {"last_date": now.date()-timedelta(days=1)})):
                fields = {"source": source, "review_state": "approved", "title": f"Test {code} {i}",
                          "url": f"https://{feed.documents[0]}/{code}/{i}.pdf",
                          "last_date": now.date()+timedelta(days=1), "age_cutoff_date": now.date()}
                n = Notification.objects.create(**{**fields, **change})
                Post.objects.create(notification=n, post_name="Test post", required_degree="Bachelor",
                                    age_min=18, age_max=35, confidence="high")
        before = (EligibilityResult.objects.count(), DecisionVersion.objects.count())
        report, errors = decision_checks(now)
        self.assertEqual(errors, [])
        for row in report.values():
            self.assertEqual(row["approved_open_posts"], 1)
            self.assertEqual(sum(row["synthetic_previews"].values()), 3)
        self.assertEqual(before, (EligibilityResult.objects.count(), DecisionVersion.objects.count()))
        self.assertFalse(mail.outbox)

    def test_unreported_and_disputed_are_never_zero(self):
        self.assertEqual(seats({"units": {"NR": None}}, "Banking"), {"unreported": 1})
        roster = {"zone_rows": {"I": {"open": {"OC": 2, "SC-II": 0, "ST": 1}}}, "disputed": ["SC-II"]}
        self.assertEqual(seats(roster, "APPSC"), {"checked": 2, "unresolved": 1})
        self.assertEqual(seats(None, "Railway"), {"missing_roster": 1})
        districts = {"unit_type": "district", "zone_rows": {"TEST": {
            "local": {"SC": 1}, "open": {"SC": 0}}}}
        self.assertEqual(seats(districts, "APPSC"), {"checked": 1, "unresolved": 1})

    def test_mismatch_is_an_audit_failure(self):
        result = {"roles": {"example": {"category": "Banking", "original_roster": {"vertical": {"UR": 1}}}},
                  "failures": []}
        with patch("eligibility.unattended.screen", return_value={"open competition seats reported": False}):
            verify(result)
        self.assertEqual(result["failures"], [{"role": "example", "reason": "seat_check_disagreement"}])
