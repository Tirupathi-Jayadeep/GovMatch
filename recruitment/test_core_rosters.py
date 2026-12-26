"""Isolated roster checks and the actual Django candidate service."""
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

from django.core import mail
from django.http import Http404
from django.test import TestCase, SimpleTestCase, override_settings
from django.utils import timezone

from accounts.models import Profile, User
from eligibility.core_checks import Facts, role_checks, service_checks, service_relief
from eligibility.core_rosters import allocation, bank_row, indexed, screen, stored
from eligibility.core_audit import UPSC_AD, receipt_categories
from eligibility.models import EligibilityResult
from eligibility.services import evaluate_for_user
from recruitment.core import REGISTRY
from recruitment.ingestion import ssc_departmental, upsc_gazette
from recruitment.ingestion.http import IngestionError
from recruitment.ingestion import upsc_rss
from recruitment.management.commands.monitor_ssc import scan
from recruitment.models import Notification, Post, Source


class SourceRecoveryTests(SimpleTestCase):
    def test_counsel_listing_is_independent_of_advertisement_16(self):
        from eligibility import counsel
        from eligibility.core_audit import UPSC_LISTING
        from eligibility.unattended import seats

        data = {"categories": {"UPSC": {"counsel_listing": UPSC_LISTING}}}
        self.assertNotIn("counsel_listing", receipt_categories(data)["UPSC"])
        ads = {"Advertisement No. 15 - 2026": counsel.URL, "Advertisement No. 16 - 2026": UPSC_AD}
        data["categories"]["UPSC"]["rss"] = {
            "status": "listing_only", "url": upsc_rss.URL, "advertisements": ads}
        self.assertEqual(receipt_categories(data)["UPSC"]["counsel_listing"], upsc_rss.URL)
        window = {"links": {counsel.URL: [UPSC_LISTING]}, "advertisements": {"15/2026": {"english": counsel.URL}}}
        data["sources"] = [{"source": "UPSC_FEED", "status": "partial", "listing_window": window}]
        self.assertEqual(receipt_categories(data)["UPSC"]["counsel_listing"], UPSC_LISTING)
        ads["Advertisement No. 15 - 2026"] = counsel.URL.replace("111226", "121226")
        result = receipt_categories(data)["UPSC"]
        self.assertNotIn("counsel_listing", result)
        self.assertEqual(result["indexed_ad"], UPSC_AD)
        roster = indexed("UPSC/15/2026/26121501212")
        self.assertEqual(roster["total"], 8)
        self.assertEqual(roster["vertical"], {"UR": 4, "EWS": 1, "OBC": 2, "SC": 1})
        self.assertEqual(roster["horizontal"], {"PwBD": 1})
        self.assertEqual(seats(roster, "UPSC"), {"checked": 4})

    def test_upsc_rss_fallback_requires_identity(self):
        content = f"""<rss><channel><title>Union Public Service Commission</title>
        <link>https://cms.upsc.gov.in/</link><item><link>{UPSC_AD}</link>
        <guid>Advertisement No. 16 - 2026</guid><description>Advertisement No. 16 - 2026</description>
        </item><item><pubDate>Thu, 01 Jan 1970 00:00:00 +0000</pubDate></item></channel></rss>""".encode()
        feed = {"status": "listing_only", "url": upsc_rss.URL, "advertisements": upsc_rss.parse(content)}
        result = receipt_categories({"categories": {"UPSC": {"rss": feed}}})["UPSC"]
        self.assertEqual(result["indexed_ad"], UPSC_AD)
        self.assertEqual(result["ad_listing"], upsc_rss.URL)
        for body in (content.replace(b"www.upsc.gov.in", b"example.org"),
                     content.replace(b"16 - 2026", b"15 - 2026"),
                     content.replace(b"241226", b"241126"), b"<!DOCTYPE rss>" + content):
            with self.assertRaises(ValueError):
                upsc_rss.parse(body)

    def test_ssc_negotiates_ten_rows_and_replays_same_head(self):
        client = Mock()
        limits = []

        def get(url):
            params = parse_qs(urlsplit(url).query)
            page = int(params["page"][0])
            limits.append(int(params["limit"][0]))
            rows = []
            for i in range((page-1)*10, page*10):
                key = str(i)
                rows.append({"id": key, "headline": "Notice", "contentType": "notice-boards",
                             "attachments": [{"path": f"uploads/masterData/NoticeBoards/{i}.pdf",
                                              "attIdtyfrId": key, "type": "application/pdf"}]})
            response = Mock(url=url)
            response.json.return_value = {"data": rows, "statusCode": 200,
                                          "paginate": {"totalRecords": 90, "currentPage": page,
                                                       "totalPerpage": "10"}}
            return response

        client.get.side_effect = get
        scan(client, {"head": "1", "hashes": {}, "records": {}, "window": [], "events": []})
        self.assertEqual(limits, [15] + [10]*8)


class RosterTests(SimpleTestCase):
    def test_commissioned_service_excludes_additional_disability_stack(self):
        for months, expected in ((59, None), (60, False)):
            f = Facts(category="SC", category_certificate=True, claim_pwbd=True,
                      dob=date(1986, 7, 1), military_route="commissioned",
                      military_release_qualifies=True, eligible_service_months=months)
            checks = service_relief(f, False, date(2026, 7, 1), ["1996-07-02", "2006-07-01"])
            self.assertIs(checks["commissioned officer DOB before government ceiling"], expected)

    def test_assistant_military_absolute_cap_and_partial_service(self):
        for months, expected in [(239, None), (240, False)]:
            f = Facts(dob=date(1975, 8, 1), military_route="ESM", eligible_service_months=months,
                      military_release_qualifies=True)
            checks = service_relief(f, True, date(2026, 8, 1), ["1998-08-02", "2006-08-01"])
            self.assertFalse(checks["military maximum age 50"])
            self.assertIs(checks["defence service plus statutory years, before community stacking"], expected)

    def test_overlap_never_adds_seats(self):
        r = bank_row([2, 1, 3, 1, 3, 10, 1, 1, 0, 0])
        self.assertEqual(r["total"], 10)
        with self.assertRaises(IngestionError):
            bank_row([2, 1, 3, 1, 3, 12, 1, 1, 0, 0])

    def test_shared_security_pool(self):
        r = indexed("CRPD/SCO/2026-27/28/security-manager")
        self.assertEqual(r, indexed("CRPD/SCO/2026-27/28/security-deputy"))
        self.assertEqual(r["total"], 60)
        self.assertIn("shared_pool", r)

    def test_cadre_seats_and_open_route(self):
        post = SimpleNamespace(post_name="RBSS role", vacancies=8)
        r = stored(ssc_departmental.DIGEST, 4, post, ["", "07 01 00 08 00"])
        result = screen(r, Facts(category="ST", claim_pwbd=True), "SSC")
        self.assertTrue(result["open competition seats reported"])
        self.assertFalse(result["claimed vertical category seats reported"])
        self.assertFalse(result["original PwBD allocation"])
        with self.assertRaises(IngestionError):
            stored(ssc_departmental.DIGEST, 4, post, ["", "07 01 01 09 00"])

    def test_railway_zero_is_distinct_from_unknown(self):
        self.assertFalse(screen(indexed("CEN-03/2026"), Facts(claim_pwbd=True),
                                "Railway")["original PwBD allocation"])
        self.assertIsNone(screen(indexed("CEN-08/2026"), Facts(claim_pwbd=True),
                                 "Railway")["original PwBD allocation"])

    def test_ap_specific_zone_and_subgroup(self):
        r = allocation(3, {"OC": 2, "SC-I": 1},
                       zone_rows={"I": {"open": {"OC": 2}, "local": {"SC-I": 1}}})
        f = Facts(category="SC", ap_subgroup="SC-I", local_claim=True, local_certificate=False,
                  roster_unit="I")
        checks = screen(r, f, "APPSC")
        self.assertFalse(checks["local certificate for selected zone"])
        self.assertTrue(checks["claimed vertical category seats reported"])
        self.assertIsNone(screen(r, Facts(category="SC"), "APPSC")["select zone and open or local row"])

    def test_unreported_bank_is_not_zero(self):
        r = {"units": {"Tripura": None}}
        self.assertEqual(list(screen(r, Facts(roster_unit="Tripura"), "Banking").values()), [None])

    def test_prior_regular_appointment(self):
        for code, threshold in (("IFS", 60), ("RBSS", 36)):
            f = Facts(cadre=code, pre_rule_regular_grade_d=True, approved_months=threshold)
            result = service_checks(code, f, set())
            self.assertTrue(result[f"pre-rule approved service >= {threshold} months"])
            self.assertFalse(result["approved months >= 72 at 2026-07-01"])

    def test_cds_ota_exception(self):
        notice = Notification(content_hash=upsc_gazette.CDS)
        post = Post(post_name="CDS · Officers’ Training Academy · women", pathways={"routes": [{}]})
        for docs in (True, False, None):
            f = Facts(cds_entry="women", previous_marriage="divorced", no_children=True,
                      not_remarried=True, divorce_documents=docs)
            self.assertIs(role_checks(notice, post, f, set())["OTA marriage condition"], docs)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class CandidateServiceTests(TestCase):
    def test_all_five_source_categories(self):
        today = timezone.localdate()
        user = User.objects.create_user(email="synthetic-roster@example.invalid", is_verified=True)
        cases = [("UPSC_FEED", 30), ("SSC_BOARD", 27), ("RRB_CEN", 33),
                 ("IBPS_CRP", 28), ("APPSC", 44)]
        self.assertEqual(len({REGISTRY[c].category for c, _ in cases}), 5)
        profile = Profile.objects.create(user=user, degree="B.Tech", profile_name="Synthetic",
                                         dob=date(2001, 1, 1), category="General")
        for code, upper in cases:
            authority = REGISTRY[code]
            with self.subTest(source=code):
                source, _ = Source.objects.get_or_create(code=code, defaults={
                    "name": authority.category, "base_url": authority.listing, "notifications_url": authority.listing})
                n = Notification.objects.create(
                    review_state="pending", title=f"Synthetic {code}", source=source,
                    url=authority.listing, age_cutoff_date=date(2026, 7, 1), last_date=today + timedelta(days=3))
                post = Post.objects.create(notification=n, post_name="Synthetic graduate post",
                                           age_min=18, age_max=upper, required_degree="Bachelor",
                                           confidence="high", source_clause="Synthetic degree requirement", source_page=1)
                with self.assertRaises(Http404):
                    evaluate_for_user(user, profile.pk, post.pk)
                self.assertFalse(EligibilityResult.objects.filter(post=post).exists())
                n.review_state = "approved"
                n.save(update_fields=["review_state"])
                for dob, category, verdict in [(date(2001, 1, 1), "General", "eligible"),
                                                (date(1975, 1, 1), "General", "not_eligible"),
                                                (date(2025-upper, 1, 1), "SC", "check")]:
                    profile.dob, profile.category = dob, category
                    profile.save(update_fields=["dob", "category"])
                    result = evaluate_for_user(user, profile.pk, post.pk)
                    self.assertEqual(result.verdict, verdict)
                    self.assertTrue(result.checks)
                self.assertEqual(result.decision_versions.count(), 3)
        self.assertEqual(EligibilityResult.objects.count(), 5)
        self.assertEqual(len(mail.outbox), 0)
