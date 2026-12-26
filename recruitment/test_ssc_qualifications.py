import json
from unittest.mock import patch

import httpx
from django.urls import reverse

from accounts.models import User
from recruitment.ingestion import ssc_qualifications as q
from recruitment.ingestion.http import IngestionError
from recruitment.test_ingestion import IngestionFixtures


class QualificationSearchTests(IngestionFixtures):
    def setUp(self):
        super().setUp()
        self.key = "abcde12345"
        self.region = "aa1234567890"
        self.code = "ZZ12326"
        self.source = dict(regionId=self.region, id="original", postCategoryCode=self.code,
                           rhqAdvertisementId=q.AD)
        child = dict(rhqPostDetailId="original", postCategoryCode=self.code,
                     rhqAdvertisementId=q.AD)
        self.detail = dict(
            self.source, postName="Farm Assistant", minAge="18", maxAge="25",
            userDepartmentName="Employer", isActive=True, selectedGenders=[],
            isSkillTestRequired=False, typeOfSkills=[], additionalRemarks="",
            rhqSelectionPost=dict(child, postSubject=[json.dumps(dict(postSubjectId=self.key))]),
            rhqPostVacancy=dict(child),
        )
        self.index = {self.code: dict(code=self.code, title="Farm Assistant",
                                     department="Employer", age_min=18, age_max=25,
                                     directory_listed=True, detail=None)}

    def respond(self, request):
        self.requests.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if str(request.url) == q.DIRECTORY:
            return httpx.Response(200, json=dict(statusCode=200, status="success", data=[self.source]))
        if request.method == "POST":
            self.assertEqual(json.loads(request.content), {
                "postCode": "", "regionId": self.region, "advertisementId": q.AD, "isActive": True,
            })
            return httpx.Response(200, json=dict(
                statusCode="200", paginate=dict(totalRecords=1, currentPage=1), data=[self.detail],
            ))
        self.assertEqual(str(request.url), q.subject_url(self.key))
        return httpx.Response(200, json={
            "statusCode": "200", "data": [{"id": self.key, "description": "Course A or B"}],
        })

    def test_resumable_verified_receipts(self):
        with self.http_client(self.respond) as client:
            data = q.collect(client, self.index)
            self.assertFalse(data["unresolved"])
            self.assertEqual(q.recover(client, data, 1)["attempted"], 1)
            self.assertEqual(q.recover(client, data, 1)["attempted"], 0)
            self.assertEqual(len(self.requests), 5)
            row = self.index[self.code]
            self.assertEqual(q.inspect_code(row, data)["state"], "unreviewed_text")
            row["detail"] = {"subject_text_sha256": "0" * 64}
            self.assertEqual(q.inspect_code(row, data)["state"], "changed_qualification")
            subject = q.read_subject(self.key)
            subject["description"] = "edited"
            q.save(q.folder() / "subjects" / (self.key + ".json"), subject)
            with self.assertRaisesMessage(IngestionError, "corrupt_subject"):
                q.read_subject(self.key)

    def test_mismatched_child_never_fetches_text(self):
        self.detail["rhqSelectionPost"]["postCategoryCode"] = "SR26"
        with self.http_client(self.respond) as client:
            data = q.collect(client, self.index)
            self.assertFalse(data["posts"])
            self.assertEqual(q.recover(client, data, 1)["total"], 0)
            self.assertEqual(q.inspect_code(self.index[self.code], data)["state"], "identity_conflict")
            self.assertEqual(data["unresolved"][self.code]["reason"], "detached_child")

    def test_robots_and_redirects(self):
        def deny(request):
            return httpx.Response(200, text="User-agent: *\nDisallow: /api/\n")
        with self.http_client(deny) as client, self.assertRaisesMessage(IngestionError, "robots_denied"):
            client.ssc_region(q.AD, self.region, 1)

        def redirect(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(307, headers={"location": q.DIRECTORY})
        with self.http_client(redirect) as client, self.assertRaisesMessage(IngestionError, "invalid_redirect"):
            client.ssc_region(q.AD, self.region, 1)

    def test_malformed_identity_and_incomplete_population(self):
        with self.http_client(self.respond) as client:
            for key in ("a/b", "abc?key=foo", None):
                with self.assertRaises(IngestionError):
                    q.subject_url(key)
                with self.assertRaises(IngestionError):
                    client.ssc_region(q.AD, key, 1)
            with self.assertRaises(IngestionError):
                q.recover(client, {}, 81)
            self.assertFalse(self.requests)
            self.index["OTHER"] = dict(self.index[self.code])
            with self.assertRaisesMessage(IngestionError, "directory_scope_changed"):
                q.collect(client, self.index)

    def test_inspection_staff_only_and_html_escaped(self):
        url = reverse("recruitment:ssc_qualifications")
        self.client.force_login(User.objects.create_user(email="person@example.invalid", password=None))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(User.objects.create_superuser(email="staff@example.invalid", password=None))
        self.assertEqual(self.client.get(url).status_code, 503)
        with patch.object(q, "inventory", return_value={"observed": "2026-12-22"}), (
            patch.object(q, "inspect_code", return_value={
                "state": "unreviewed_text",
                "subject": {"description": "<script>unsafe()</script>", "url": q.subject_url(self.key)}
            })
        ):
            response = self.client.get(url, {"q": "MP10826"})
            self.assertContains(response, "Cancelled")
            self.assertContains(response, "&lt;script&gt;unsafe()&lt;/script&gt;")
            self.assertNotContains(response, "SR10326")
            self.assertIn("no-store", response["Cache-Control"])

    def test_saved_inventory_has_no_unexpected_code_or_changed_receipt(self):
        from django.conf import settings
        from recruitment.ingestion.ssc_evidence import load_index
        from collections import Counter

        with self.settings(INGESTION_LOG_PATH=settings.BASE_DIR / "logs" / "ingestion.log"):
            if not (q.folder() / "directory.json").exists():
                self.skipTest("Private evidence not present")
            data = q.inventory()
            index = load_index()
            states = Counter(q.inspect_code(row, data)["state"] for row in index.values())
            self.assertEqual(states, {
                "absent_from_directory": 33, "identity_conflict": 1,
                "matches_reviewed_text": 61, "mapped_clauses": 271, "ambiguous_clauses": 20,
            })
            data["posts"]["SR10326"]["subjects"] = data["posts"]["SR10226"]["subjects"]
            with self.assertRaises(IngestionError):
                q.validate_inventory(data)
            self.client.force_login(User.objects.create_superuser(email="ssc@example.invalid",
                                                                  password=None))
            url = reverse("recruitment:ssc_qualifications")
            for scope, expected in [("mapped_clauses", 271), ("ambiguous_clauses", 20)]:
                result = self.client.get(url, {"scope": scope})
                self.assertContains(result, f"{expected} matching codes")
                self.assertTrue(all(row["recovered"]["state"] == scope
                                    for row in result.context["page_obj"]))
            self.assertContains(self.client.get(url, {"scope": "ambiguous_clauses", "q": "WR13326"}),
                                "No post codes match")
            for code, marker in [("CR10226", "identifiers disagree"),
                                 ("NE11526", "needs interpretation"),
                                 ("NE11626", "Alternative 3"),
                                 ("WR13326", "24 months"),
                                 ("NR10326", "Recognized BSc in Agriculture"),
                                 ("MP10826", "cancelled post")]:
                self.assertContains(self.client.get(reverse("recruitment:ssc_qualifications"),
                                                    {"q": code}), marker)
