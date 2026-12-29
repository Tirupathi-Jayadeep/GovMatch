import json
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from selectolax.lexbor import LexborHTMLParser

from recruitment.ingestion import railway_annexures, sbi_registration as sbi
from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.scrapers.core import UPSC
from scripts.daily_ingestion import listing_changes
from scripts.daily_sources import comparison_snapshot, daily_sources


class SourceContinuityTests(SimpleTestCase):
    @patch("scripts.daily_sources.time.sleep")
    @patch("scripts.daily_sources.socket.getaddrinfo")
    def test_resume_waits_for_dns_without_requiring_every_source(self, resolve, sleep):
        from scripts.daily_sources import wait_for_network

        resolve.side_effect = [OSError(), OSError(), OSError(), [object()]]
        self.assertEqual(wait_for_network(["SSC_BOARD", "APPSC"]), "reconnected")
        sleep.assert_called_once_with(30)
        self.assertEqual(wait_for_network([]), "no_core_sources")
        with patch("scripts.daily_sources.time.monotonic", side_effect=[0, 301]):
            resolve.side_effect = OSError()
            self.assertEqual(wait_for_network(["SSC_BOARD"]), "timeout")

    def test_ssc_shortlisting_correction_requires_exact_edition_and_clause(self):
        from recruitment.ingestion.supplements import SSC_PHASE_XIV_SHORTLIST, summary

        page = ("Phase-XIV/2026/Selection Posts para 19.8 28.12.2026 "
                "For each vacancy reserved for any Horizontal category, in the ratio of 1:30")
        self.assertIn("1:30", summary("SSC_BOARD", SSC_PHASE_XIV_SHORTLIST, [page]))
        self.assertFalse(summary("SSC_BOARD", "0" * 64, [page]))
        with self.assertRaises(IngestionError):
            summary("SSC_BOARD", SSC_PHASE_XIV_SHORTLIST, [page.replace("1:30", "1:10")])

    def test_idle_request_released_on_error(self):
        from scripts.daily_ingestion import prevent_idle_sleep

        setter = MagicMock(return_value=1)
        with self.assertRaises(RuntimeError):
            with prevent_idle_sleep(True, setter) as active:
                self.assertTrue(active)
                raise RuntimeError("interrupted")
        self.assertEqual([c.args for c in setter.call_args_list], [(0x80000001,), (0x80000000,)])
        setter.reset_mock()
        with prevent_idle_sleep(False, setter) as active:
            self.assertFalse(active)
        setter.assert_not_called()

    @patch("scripts.daily_ingestion.time.sleep")
    def test_supplements_retry_only_pure_transport_failures(self, pause):
        from scripts.daily_ingestion import observe_supplement

        denied = {"status": "unavailable", "reason": "robots_denied"}
        dns = {"status": "unavailable", "reason": "dns_failed"}
        for initial in (dns, [dns], {"a": dns, "b": dns}):
            fetch = MagicMock(side_effect=[initial, denied])
            result = {}
            observe_supplement(result, "probe", fetch)
            self.assertEqual(result["probe"], denied)
            self.assertEqual(result["supplement_first_attempt"]["probe"], initial)
            pause.assert_called_once_with(60)
            pause.reset_mock()
        for initial in ([dns, denied], {"a": dns, "b": {"status": "registration_only"}},
                        denied, {"status": "unavailable", "reason": "http_not_found"}, {}):
            fetch = MagicMock(return_value=initial)
            observe_supplement({}, "probe", fetch)
            fetch.assert_called_once()
            pause.assert_not_called()

    @patch("recruitment.ingestion.railway_annexures.download_pdf")
    def test_je_unavailable_stops_requests_on_denied_host(self, fetch):
        fetch.side_effect = IngestionError("robots_denied")
        data = railway_annexures.je_documents(MagicMock())
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(data["detailed"]["reason"], "robots_denied")
        self.assertEqual(data["correction_2"]["status"], "not_checked")

    @patch("recruitment.ingestion.railway_annexures.read_pages")
    @patch("recruitment.ingestion.railway_annexures.download_pdf", return_value=b"test")
    def test_je_contents_must_match_and_never_auto_promote(self, download, read):
        read.side_effect = [(["CEN 04/2026 Junior Engineer ANNEXURE-B Ranchi EWS"], 1),
                            (["CEN 04/2025 JE Corrigendum No. 1"], 1),
                            (["CEN No. 04/2026 JE Amendment No. 2"], 1)]
        data = railway_annexures.je_documents(MagicMock())
        self.assertEqual(data["detailed"]["status"], "requires_review")
        self.assertEqual(data["correction_1"]["status"], "identity_unconfirmed")
        self.assertEqual(data["correction_2"]["status"], "requires_review")

    @patch("scripts.daily_sources.time.sleep")
    @patch("scripts.daily_sources.collect")
    def test_only_transient_incomplete_source_with_no_writes_retried(self, collect, sleep):
        rows = [{"source": code, "status": "failed", "error_codes": errors, "created": written}
                for code, errors, written in (
                    ("APPSC", ["dns_failed"], 0), ("SBI", ["http_not_found"], 0),
                    ("UPSC_FEED", ["network_failed", "robots_denied"], 0),
                    ("IBPS_CRP", ["network_failed"], 1))]
        collect.side_effect = [{"sources": rows}, {"sources": [{"source": "APPSC", "status": "success"}]}]
        result = daily_sources()
        self.assertEqual(collect.call_count, 2)
        collect.assert_called_with("APPSC")
        sleep.assert_called_once_with(60)
        self.assertEqual(result["sources"][0]["status"], "success")
        self.assertEqual(result["transport_retries"][0]["errors"], ["dns_failed"])

    def test_last_positive_measurements_survive_two_network_outages(self):
        def receipt(timestamp, digest, closing):
            return {"finished_at": timestamp, "sources": [], "categories": {
                "Banking": {"sbi_registrations": {"campaign": {
                    "status": "registration_only", "closing": closing, "url": "registration"}}},
                "Railway": {"annexures": {"05/2026": {
                    "status": "verified_original", "sha256": digest, "url": "pdf", "boards": {"big": {}}}}}}}
        original = receipt("first", "A", "2026-12-30")
        outage = {"sources": [], "categories": {"Railway": {"annexures": {"05/2026": {"status": "dns_failed"}}}}}
        baseline = comparison_snapshot(original, outage)
        following = comparison_snapshot({**outage, "comparison_snapshot": baseline}, outage)
        self.assertNotIn("boards", following["categories"]["Railway"]["annexures"]["05/2026"])
        self.assertEqual(listing_changes(following, outage), {})
        updates = listing_changes(following, receipt("third", "B", "2027-01-01"))
        self.assertIn("changed_sbi_registrations", updates["SBI"])
        self.assertIn("changed_annexures", updates["RRB_CEN"])
        self.assertNotIn("comparison_snapshot", following)
        self.assertEqual(outage["categories"]["Railway"]["annexures"]["05/2026"], {"status": "dns_failed"})

    def test_upsc_same_url_replacement_signal(self):
        def observation(size):
            scraper = UPSC(client=MagicMock())
            scraper.window = {"links": {}, "pages": {"cms": "digest"}}
            scraper.items = {}
            base = "https://www.upsc.gov.in/uploads/2026/12/AdvtNo-16-2026-"
            ad = {"advertisementNumber": "16 - 2026", "displayTitle": "Advertisement 16/2026",
                  "postingDate": "24/12/2026", "size": size,
                  "pdfEnglishUrl": base+"Engl-241226.pdf", "pdfHindiUrl": base+"Hindi-241226.pdf"}
            page = LexborHTMLParser("<script>"+json.dumps({"advertisements": [ad]})+"</script>")
            scraper.collect("https://cms.upsc.gov.in/advertisements/", page)
            return {"sources": [{"source": "UPSC_FEED", "listing_window": scraper.window}]}
        updates = listing_changes(observation("100 KB"), observation("102 KB"))
        self.assertEqual(updates["UPSC_FEED"]["new_document_links"], [])
        self.assertIn("16/2026", updates["UPSC_FEED"]["changed_advertisements"])

    def test_sbi_discovery_rejects_other_hosts_queries_and_mislabeled_links(self):
        label = "SBI Recruitment of officers Registration From 30-Nov-2026"
        valid = sbi.ROOT + "sbitestnov26/"
        page = LexborHTMLParser("".join(f'<a href="{url}">{title}</a>' for url, title in [
            (valid, label), (sbi.ROOT+"sbiinvalid/?token=test", label),
            ("https://example.org/sbifalse/", label), (sbi.ROOT+"sbifake/", "Other bank")]))
        listings = sbi.public_listings(page)
        self.assertEqual(list(listings), ["sbitestnov26"])
        self.assertEqual(listings["sbitestnov26"]["opening"], "2026-11-30")
        before = {"sources": [{"source": "IBPS_CRP", "listing_window": {"pages": {"home": "a"},
                                                                        "sbi_listings": {}}}]}
        after = {"sources": [{"source": "IBPS_CRP", "listing_window": {"pages": {"home": "b"},
                                                                       "sbi_listings": listings}}]}
        self.assertEqual(listing_changes(before, after)["SBI"]["new_or_changed_ibps_listings"], listings)

    @patch.dict(sbi.CAMPAIGNS, {}, clear=True)
    def test_new_campaign_needs_matching_issuer_and_opening(self):
        url = sbi.ROOT+"sbitestnov26/"
        leads = {"sbitestnov26": {"url": url, "opening": "2026-11-30"}}
        factory = MagicMock()
        response = factory.return_value.__enter__.return_value.get.return_value
        response.url, response.status_code = url, 200
        response.content = b"""<title>SBI CRPD/SCO/2026-27/99</title><table>
            <tr><td>Commencement of online registration of application</td><td>30/11/2026</td></tr>
            <tr><td>Closure of registration of application</td><td>30/12/2026</td></tr></table>"""
        found = sbi.observe(factory, listings=leads)
        self.assertEqual(found["CRPD/SCO/2026-27/99"]["status"], "registration_only")
        leads["sbitestnov26"]["opening"] = "2026-12-01"
        invalid = sbi.observe(factory, listings=leads)
        self.assertEqual(invalid["listing/sbitestnov26"]["reason"], "opening_date_conflict")
        response.content = response.content.replace(b"CRPD", b"FAKE")
        self.assertEqual(sbi.observe(factory, listings=leads)["listing/sbitestnov26"]["status"], "unavailable")
