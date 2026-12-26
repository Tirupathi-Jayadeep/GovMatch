from io import StringIO

from django.conf import settings
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings

from recruitment.ingestion import ssc_qualifications as q
from recruitment.ingestion.ssc_clauses import clause_groups, group_clauses, structure
from recruitment.ingestion.ssc_evidence import load_index


class ClauseTests(SimpleTestCase):
    def test_invalid_maps_are_rejected(self):
        first = (0, 3, 1, "education", None)
        for second in [(2, 7, 2, "skill", None), (5, 7, 2, "skill", None),
                       (4, 6, 2, "skill", None), (4, 7, 3, "training", None),
                       (4, 7, 2, "education", 12), (4, 7, 2, "experience", True),
                       (4, 7, 2, "experience", 0), (4, 7, 2, "unknown", None)]:
            with self.subTest(second=second), self.assertRaises(ValueError):
                group_clauses("abc def", [first, second])

    def test_subject_must_match_receipt_and_manifest(self):
        key, digest = q.SUBJECTS["NE11626"]
        with self.assertRaises(ValueError):
            structure("NE11626", dict(id=key, sha256=digest, description="changed"))

    def test_cancelled_never_enters_clause_preview(self):
        with self.assertRaises(CommandError):
            call_command("preview_ssc_routes", "MP10826")


@override_settings(INGESTION_LOG_PATH=settings.BASE_DIR / "logs" / "ingestion.log")
class EvidenceTests(SimpleTestCase):
    def setUp(self):
        if not (q.folder() / "directory.json").exists():
            self.skipTest("Private SSC directory missing")

    def test_reconstruct_every_mapped_description(self):
        data = q.inventory()
        mapped = {}
        for code, row in load_index().items():
            item = q.inspect_code(row, data)
            if "clauses" not in item:
                continue
            mapped[code] = item["clauses"]
            parts = [c for _, group in clause_groups(mapped[code]) for c in group]
            ordered = sorted(parts, key=lambda c: c["start"])
            self.assertEqual("".join(c["text"] for c in ordered).replace(" ", ""),
                             "".join(item["subject"]["description"].split()), code)
        self.assertEqual(len(mapped), 291)
        self.assertEqual(sum(m["ambiguous"] for m in mapped.values()), 20)
        self.assertIn("licence", [c["kind"] for c in mapped["WR12926"]["common"]])
        self.assertEqual([c["months"] for _, group in clause_groups(mapped["NE11626"])
                          for c in group if c["months"]], [12, 24, 36])
        self.assertTrue(mapped["NR12726"]["ambiguous"])

    def test_route_comparisons_and_inclusive_bounds(self):
        for dob, window in [("1996-01-02", "Within"), ("2008-01-01", "Within"),
                            ("2008-01-02", "Outside")]:
            out = StringIO()
            call_command("preview_ssc_routes", "WR13326", "--dob", dob,
                         "--experience", "18 months", stdout=out)
            first, second = out.getvalue().split("Alternative 2")
            self.assertIn(window + " base window", first)
            self.assertIn("24 months · below duration", first)
            self.assertIn("12 months · duration alone met", second)
            self.assertIn("No current eligibility", first)

    def test_uncertain_experience_is_never_an_automatic_match(self):
        out = StringIO()
        call_command("preview_ssc_routes", "NE11526", "--experience", "1-3 years", stdout=out)
        self.assertIn("Unresolved wording", out.getvalue())
        self.assertEqual(out.getvalue().count("unknown duration"), 3)
