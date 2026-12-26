"""No server is started or stopped by these tests."""
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from scripts.daily_database import ensure_local_server


class DatabasePreflightTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        folder = self.home / "PostgreSQL" / "17" / "data"
        folder.mkdir(parents=True)
        (folder / "PG_VERSION").write_text("17\n")
        self.config = dict(ENGINE="django.db.backends.postgresql", HOST="127.0.0.1", PORT="5432",
                           USER="local", NAME="govmatch")
        self.run = Mock()

    def preflight(self, *results):
        self.run.side_effect = [CompletedProcess([], code, stdout=out) for code, out in results]
        return ensure_local_server(self.config, self.home / "server.log", home=self.home, run=self.run,
                                   pause=lambda seconds: None)

    def test_waits_for_existing_recovery_without_second_start(self):
        self.assertEqual(self.preflight((0, ""), (1, ""), (1, ""), (0, ""), (0, "")), "waited_for_recovery")
        with self.assertRaises(RuntimeError):
            self.preflight((0, ""), (1, ""), (2, ""))

    def test_existing_server_untouched(self):
        self.assertEqual(self.preflight((0, ""), (0, "")), "already_running")
        self.assertEqual(self.run.call_count, 2)

    def test_only_stopped_loopback_cluster_can_start(self):
        self.assertEqual(self.preflight((3, ""), (2, ""), (0, "5432"), (0, "localhost"),
                                        (0, ""), (0, "")), "started")
        self.assertEqual(self.run.call_args_list[4].args[0][1], "start")

    def test_conflicting_state_or_listener_fails_closed(self):
        for status, listener in [(0, 2), (3, 0), (4, 2), (3, 1)]:
            with self.assertRaises(RuntimeError):
                self.preflight((status, ""), (listener, ""))
        with self.assertRaises(RuntimeError):
            self.preflight((3, ""), (2, ""), (0, "5432"), (0, "*"))
        self.config["HOST"] = "db.example.org"
        with self.assertRaises(RuntimeError):
            self.preflight()
        self.assertFalse(any("start" in c.args[0] for c in self.run.call_args_list))

    def test_failed_or_unready_start_is_not_success(self):
        for code in (0, 1):
            with self.assertRaises(RuntimeError):
                self.preflight((3, ""), (2, ""), (0, "5432"), (0, "127.0.0.1"), (code, ""), (1, ""))
