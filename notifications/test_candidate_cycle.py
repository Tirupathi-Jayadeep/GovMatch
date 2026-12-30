"""Local SMTP accepted/refused integration. Nothing is relayed or persisted outside tests."""
import json
from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from io import StringIO
from pathlib import Path
from socketserver import StreamRequestHandler, TCPServer
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from notifications.models import Alert
from notifications.services import deliver_pending_alerts, process_reminders
from notifications.test_phase8 import Phase8Fixtures


@contextmanager
def mailbox(refuse=False):
    received = []

    class Sink(StreamRequestHandler):
        timeout = 4

        def handle(self):
            self.wfile.write(b"220 localhost\r\n")
            while line := self.rfile.readline():
                verb = line.split()[0].upper()
                if verb == b"QUIT":
                    self.wfile.write(b"221 bye\r\n")
                    return
                if verb == b"DATA":
                    self.wfile.write(b"354 message\r\n")
                    body = []
                    while chunk := self.rfile.readline():
                        if chunk == b".\r\n":
                            break
                        body.append(chunk)
                    if refuse:
                        self.wfile.write(b"550 refused\r\n")
                        continue
                    received.append(BytesParser(policy=policy.default).parsebytes(b"".join(body)))
                self.wfile.write(b"250 OK\r\n")

    with TCPServer(("127.0.0.1", 0), Sink) as server:
        worker = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            with override_settings(
                EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
                EMAIL_HOST="127.0.0.1", EMAIL_PORT=server.server_address[1],
                EMAIL_HOST_USER="", EMAIL_HOST_PASSWORD="", EMAIL_TIMEOUT=4,
                DEFAULT_FROM_EMAIL="sender@example.invalid", EMAIL_USE_TLS=False,
                EMAIL_USE_SSL=False,
            ):
                yield received
        finally:
            server.shutdown()
            worker.join()


@override_settings(ENVIRONMENT="development", DB_IS_LOCAL=True)
class CandidateCycleTests(Phase8Fixtures):
    def test_incremental_sweep_and_pair_failure_recovery(self):
        from notifications.services import _process_candidate_post, process_recruitment_alerts
        from notifications.models import MatchCheckpoint

        def fail_one(profile_id, *args):
            if profile_id == self.profile.pk:
                raise ValueError("bad candidate")
            return _process_candidate_post(profile_id, *args)

        with patch("notifications.services._process_candidate_post", side_effect=fail_one):
            stats = process_recruitment_alerts(incremental=True)
        self.assertEqual(stats["errors"], 1)
        self.assertEqual(stats["evaluated"], 1)
        self.assertFalse(MatchCheckpoint.objects.exists())
        self.cycle()
        with patch("notifications.services._process_candidate_post", wraps=_process_candidate_post) as run:
            self.cycle()
            run.assert_not_called()
            self.profile.degree = "Diploma"
            self.profile.save(update_fields=["degree"])
            self.cycle()
            self.assertEqual(run.call_count, 1)
            self.post.age_max = 35
            self.post.save(update_fields=["age_max"])
            self.cycle()
            self.assertEqual(run.call_count, 3)

    def test_temporary_rejection_retries_are_bounded(self):
        from smtplib import SMTPDataError

        self.tracked()
        process_reminders()
        with patch("accounts.email.EmailMultiAlternatives.send", side_effect=SMTPDataError(451, b"later")):
            for attempt in (1, 2):
                self.assertEqual(deliver_pending_alerts()["deferred"], 1)
                self.assertEqual(Alert.objects.get().retry_count, attempt)
                self.assertNotIn("deferred", deliver_pending_alerts())
                Alert.objects.update(retry_after=None)
            self.assertEqual(deliver_pending_alerts()["failed"], 1)
        self.assertEqual(Alert.objects.get().email_state, "failed")

    def test_ambiguous_timeout_stays_failed_without_poisoning_future_cycles(self):
        self.tracked()
        process_reminders()
        with patch("accounts.email.send_alert_email", side_effect=TimeoutError()) as send:
            self.assertEqual(deliver_pending_alerts()["failed"], 1)
            self.assertEqual(deliver_pending_alerts()["failed"], 0)
            send.assert_called_once()
        with override_settings(ENVIRONMENT="production"), patch(
            "notifications.management.commands.candidate_cycle.validate_delivery"
        ), patch("accounts.email.send_alert_email", return_value=True):
            result = self.cycle(target="production", send_email=True)
            self.assertEqual(result["failed"], 1)
            self.assertEqual(result["status"], "ok")

    @override_settings(INGESTION_ENABLED_SOURCES=["SSC_BOARD"])
    def test_digest_preview_and_verified_staff_only(self):
        from recruitment.models import IngestionRun

        IngestionRun.objects.create(source_code="SSC_BOARD", status="failed")
        out = StringIO()
        call_command("staff_digest", stdout=out)
        self.assertEqual(json.loads(out.getvalue())["failed_sources_last_24h"], ["SSC_BOARD"])
        with self.assertRaises(CommandError):
            call_command("staff_digest", send_email=True, stdout=out)
        with override_settings(REVIEW_DIGEST_RECIPIENTS=[self.user.email]), patch(
            "notifications.management.commands.staff_digest.validate_delivery"
        ), patch("notifications.management.commands.staff_digest.EmailMessage.send", return_value=1) as send:
            with self.assertRaises(CommandError):
                call_command("staff_digest", send_email=True, stdout=out)
            send.assert_not_called()
            self.user.is_staff = True
            self.user.save(update_fields=["is_staff"])
            call_command("staff_digest", send_email=True, stdout=out)
            send.assert_called_once()

    def setUp(self):
        super().setUp()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "candidate-cycle.json"
        override = override_settings(INGESTION_LOG_PATH=self.log.with_name("ingestion.log"))
        override.enable()
        self.addCleanup(override.disable)

    def cycle(self, target="development", **opts):
        out = StringIO()
        call_command("candidate_cycle", target=target, stdout=out, **opts)
        return json.loads(out.getvalue())

    def test_cycle_idempotent_local_no_delivery(self):
        self.tracked()
        with mailbox() as received:
            first = self.cycle()
            self.assertEqual(first["reminders"]["created"], 1)
            self.assertEqual(first["status"], "ok")
            repeat = self.cycle()
            self.assertEqual(repeat["matches"]["created"], 0)
            self.assertEqual(repeat["reminders"]["created"], 0)
            self.assertEqual(json.loads(self.log.read_text()), repeat)
            self.assertNotIn(self.user.email, self.log.read_text())
            self.assertFalse(received)

    def test_cycle_surfaces_new_materials_only_on_applied_jobs(self):
        from recruitment.models import PreparationResource

        self.tracked("applied")
        self.post.refresh_from_db()
        item = PreparationResource(
            post=self.post, kind="pattern", title="Paper layout", section="Page 6",
            url="https://ssc.gov.in/selection.pdf",
        )
        item.verify()
        item.save()
        self.assertEqual(self.cycle()["preparation"], {"created": 1, "resources": 1})
        self.assertEqual(self.cycle()["preparation"]["created"], 0)
        self.assertEqual(Alert.objects.get(type="preparation").email_state, "suppressed")
        self.assertNotIn(item.url, self.log.read_text())

    def test_reject_unsafe_processing_before_any_mutation(self):
        with self.assertRaises(CommandError):
            self.cycle(send_email=True)
        with self.assertRaises(CommandError):
            self.cycle(target="production")
        with override_settings(DB_IS_LOCAL=False), self.assertRaises(CommandError):
            self.cycle()
        with mailbox(), override_settings(ENVIRONMENT="production", DEBUG=False):
            with self.assertRaises(CommandError):
                self.cycle(target="production", send_email=True)
        self.assertFalse(self.log.exists())
        self.assertFalse(Alert.objects.exists())

    @override_settings(ENVIRONMENT="production", DEBUG=False, EMAIL_USE_TLS=True,
                       EMAIL_USE_SSL=False, EMAIL_HOST="smtp.example.invalid",
                       EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
                       DEFAULT_FROM_EMAIL="sender@example.invalid")
    @patch.dict("os.environ", SMTP_FROM_EMAIL="sender@example.invalid")
    def test_unversioned_pending_requires_review(self):
        self.alert(email_state="pending")
        with patch("accounts.email.send_alert_email", return_value=True):
            with self.assertRaises(CommandError):
                self.cycle(target="production", send_email=True)
        self.assertEqual(json.loads(self.log.read_text())["status"], "review")
        self.assertEqual(Alert.objects.get(event_key=None).email_state, "pending")

    def test_smtp_accepted_once_and_preferences_rechecked(self):
        self.tracked()
        self.tracked(user=self.other, profile=self.other_profile)
        process_reminders()
        self.other.notification_pref_email = False
        self.other.save(update_fields=["notification_pref_email"])
        with mailbox() as received:
            stats = deliver_pending_alerts(versioned_only=True)
            self.assertEqual(stats, {"sent": 1, "failed": 0, "suppressed": 1})
            self.assertEqual(deliver_pending_alerts()["sent"], 0)
            self.assertEqual(len(received), 1)
            msg = received[0]
            self.assertEqual(msg["To"], self.user.email)
            self.assertIn("Deadline reminder", msg.get_body(("plain",)).get_content())
            self.assertIn(self.notice.url, msg.get_body(("html",)).get_content())

    def test_smtp_refusal_no_automatic_retry(self):
        self.tracked()
        process_reminders()
        with mailbox(refuse=True) as received:
            self.assertEqual(deliver_pending_alerts(versioned_only=True)["failed"], 1)
            self.assertFalse(received)
        with mailbox() as received:
            self.assertEqual(deliver_pending_alerts(versioned_only=True)["sent"], 0)
            self.assertFalse(received)
        self.assertEqual(Alert.objects.get().email_state, "failed")
