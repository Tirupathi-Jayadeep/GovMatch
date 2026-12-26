import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase

from recruitment.management.commands import monitor_ssc as watch


def listing(*keys, title="Notice"):
    return len(keys), {key: {"title": title, "urls": [f"https://ssc.gov.in/{key}.pdf"]}
                       for key in keys}


class SSCMonitorTests(SimpleTestCase):
    def test_transport_recovery_respects_denials_and_retry_budget(self):
        from scripts.daily_ingestion import observe_ssc

        for reasons, status in (
            (["network_failed", None], "success"),
            (["network_failed", "network_failed"], "failed"),
            (["access_denied"], "failed"), (["robots_denied"], "failed"),
            (["retry_later"], "failed"), (["incomplete"], "failed"),
        ):
            outcomes = iter(reasons)

            def attempt(command, *, full, stdout, stderr):
                reason = next(outcomes)
                self.assertFalse(full)
                if reason:
                    stdout.write(json.dumps({"status": "failed", "reason": reason}))
                    raise CommandError("Simulated observation failure")
                stdout.write(json.dumps({"status": "success"}))

            with (
                patch("django.core.management.call_command", side_effect=attempt),
                patch("scripts.daily_ingestion.time.sleep") as delay
            ):
                result = observe_ssc(False)
                self.assertEqual(result["status"], status)
                self.assertEqual(result["attempts"], len(reasons))
                self.assertEqual(delay.call_count, len(reasons) - 1)

    def test_weekly_reconciliation_catches_up_after_missed_runs(self):
        from datetime import datetime, timedelta, timezone
        from scripts.daily_ingestion import full_scan_due

        now = datetime(2026, 12, 22, tzinfo=timezone.utc)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ssc-full.json"
            self.assertTrue(full_scan_due(path, now))
            path.write_text(json.dumps({"summary": {
                "status": "success", "full": True, "rows": 753, "total": 753,
                "checked_at": now.isoformat(),
            }}), encoding="utf-8")
            self.assertFalse(full_scan_due(path, now + timedelta(days=6)))
            self.assertTrue(full_scan_due(path, now + timedelta(days=7)))
            self.assertTrue(full_scan_due(path, now + timedelta(days=12)))
            path.write_text("{}", encoding="utf-8")
            self.assertTrue(full_scan_due(path, now))

    def test_full_inventory_checks_tail_and_detects_disappearance(self):
        pages = [(90, listing(*(str(i) for i in range(n, n + 10)))[1]) for n in range(0, 90, 10)]
        with patch.object(watch, "BASELINE", "1"), (
            patch.object(watch, "read_page", side_effect=pages + pages[:1])
        ):
            full = watch.scan(None, None, full=True)
        self.assertEqual(full["summary"]["rows"], 90)
        shortened = [(80, rows) for _, rows in pages[:8]]
        with patch.object(watch, "read_page", side_effect=shortened + shortened[:1]):
            later = watch.scan(None, full, full=True)
        self.assertEqual(later["summary"]["missing"], list(map(str, range(80, 90))))

    def test_change_types_and_same_url_pdf(self):
        title = "Stenographers Limited Departmental Examination 2026"
        first = listing(watch.BASELINE, "middle", "tail", title=title)
        second = listing("new", watch.BASELINE, "tail", title=title)
        second[1]["tail"]["title"] = "Correction"
        with patch.object(watch, "read_page", side_effect=[first, first, second, second]), (
            patch.object(watch, "download_pdf", side_effect=[b"a"] * 3 + [b"b"] * 2)
        ):
            old = watch.scan(None, None)
            new = watch.scan(None, old)
        report = new["summary"]
        self.assertEqual(report["added"], ["new"])
        self.assertEqual(report["missing"], ["middle"])
        self.assertEqual(report["edited"], ["tail"])
        self.assertEqual(report["pdf_changed"], [f"https://ssc.gov.in/{watch.BASELINE}.pdf"])
        self.assertEqual(new["events"][0]["before"]["tail"]["title"], title)

    def test_overlap_drift_or_absent_boundary_fails(self):
        for pages in (
            [listing("unknown")],
            [listing(watch.BASELINE), listing("other")],
            [(20, {"same": {}}), (20, {"same": {}})],
        ):
            with patch.object(watch, "read_page", side_effect=pages), self.assertRaises(ValueError):
                watch.scan(None, None)

    def test_expands_until_anchor(self):
        pages = [(90, listing(*(str(i) for i in range(n, n + 10)))[1]) for n in range(0, 90, 10)]
        with patch.object(watch, "BASELINE", "85"), (
            patch.object(watch, "read_page", side_effect=pages + pages[:1])
        ):
            self.assertEqual(watch.scan(None, None)["summary"]["rows"], 90)

    def test_invalid_attachment_fails(self):
        client = Mock()
        client.get.return_value.url = watch.board_url(1)
        client.get.return_value.json.return_value = {
            "statusCode": 200, "paginate": {"currentPage": 1, "totalRecords": 1},
            "data": [{"id": "abc", "headline": "title", "contentType": "notice-boards",
                      "attachments": [{"attIdtyfrId": "other", "path": "unbound"}]}],
        }
        with self.assertRaises(ValueError):
            watch.read_page(client, 1)

    def test_checkpoint_retained_on_gap(self):
        with TemporaryDirectory() as tmp, self.settings(INGESTION_LOG_PATH=Path(tmp) / "run.log"):
            with patch.object(watch, "read_page", return_value=listing(watch.BASELINE)):
                call_command("monitor_ssc", stdout=io.StringIO())
            path = Path(tmp) / "ssc-watch.json"
            before = path.read_bytes()
            out = io.StringIO()
            with patch.object(watch, "read_page", return_value=listing("different")), (
                self.assertRaises(CommandError)
            ):
                call_command("monitor_ssc", stdout=out)
            self.assertEqual(json.loads(out.getvalue())["status"], "failed")
            self.assertEqual(before, path.read_bytes())
