"""Notification tests. All state is temporary and no SSH connection is made."""
import io
import json
import os
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import notify

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from test_t3r import (V2_THREADS_TABLE, V2_OTHER_TABLES, insert_v2_request,
                      insert_v2_threads, v2_thread)

THREAD = "mcp:launch:" + "a" * 64
UUID = "12345678-1234-1234-1234-123456789abc"
LOG = {"project_id": "p1", "sender": "log"}
SSH = {"project_id": "p1", "sender": "ssh", "host": "gadget-vm"}


class Detection(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.path = self.home / ".t3/userdata/statev2.sqlite"
        self.path.parent.mkdir(parents=True)
        self.history = self.home / "notify.sqlite"
        self.sent = []
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.executescript("PRAGMA journal_mode=WAL; PRAGMA wal_autocheckpoint=0;"
                              + V2_THREADS_TABLE + V2_OTHER_TABLES)
        insert_v2_threads(self.db, [v2_thread(THREAD, "t1")])
        self.run_status("running")

    def run_status(self, status, ordinal=1, thread=THREAD):
        self.db.execute("""
            INSERT INTO orchestration_v2_projection_runs
              (thread_id, run_id, ordinal, status, payload_json)
            VALUES (?, ?, ?, ?, '{"summary":"SENTINEL"}')
        """, (thread, f"{thread}-{ordinal}", ordinal, status))

    def update(self, stamp):
        self.db.execute("UPDATE orchestration_v2_projection_threads SET updated_at=?",
                        (stamp,))

    def check(self, config=LOG, send=None):
        self.db.commit()
        notify.check(self.path, self.history, config, send or self.sent.append)

    def test_cold_start_wal_restart_and_follow_up(self):
        self.run_status("completed", 2)
        self.check()
        self.check()
        self.assertEqual(self.sent, [])
        self.update("t2")  # metadata edit, still the same run
        self.check()
        self.assertEqual(self.sent, [])
        self.run_status("running", 3)
        self.check()
        self.update("t3")
        self.db.execute("UPDATE orchestration_v2_projection_runs SET status='failed'"
                        " WHERE ordinal=3")
        # A separate reader sees no uncommitted writes.
        notify.check(self.path, self.history, LOG, self.sent.append)
        self.assertEqual(self.sent, [])
        self.check()
        self.assertTrue(Path(str(self.path) + "-wal").exists())
        self.check()  # every check reopens history, just like a restart
        self.assertEqual(self.sent, [f"[t3-muse] thread {THREAD} failed."])
        self.run_status("completed", 4)
        self.update("t4")
        self.check()
        # A fast follow-up can both start and finish between snapshots.
        self.run_status("completed", 5)
        self.update("t5")
        self.check()
        self.assertEqual(self.sent[1:], [f"[t3-muse] thread {THREAD} completed."] * 2)

    def test_pending_overrides_end_and_coalesces_by_thread_state_timestamp(self):
        self.check()
        self.run_status("completed", 2)
        for rid, kind in [("q1", "user_input"), ("q2", "user_input"), ("a", "command")]:
            insert_v2_request(self.db, rid, THREAD, kind, "pending")
        self.check()
        self.assertCountEqual(self.sent, [f"[t3-muse] thread {THREAD} question.",
                                          f"[t3-muse] thread {THREAD} approval-waiting."])
        self.update("t2")
        self.check()
        self.assertEqual(len(self.sent), 2)
        insert_v2_request(self.db, "q3", THREAD, "user_input", "pending")
        self.check()
        self.assertEqual(self.sent[2:], [f"[t3-muse] thread {THREAD} question."])
        self.db.execute("UPDATE orchestration_v2_projection_runtime_requests SET status='resolved'")
        self.check()
        self.assertEqual(self.sent[3:], [f"[t3-muse] thread {THREAD} completed."])
        self.assertNotIn(b"SENTINEL", self.history.read_bytes())

    def test_project_scope_archives_and_subagent_waits_without_list_cap(self):
        child = "thread:subagent:" + "b" * 16
        insert_v2_threads(self.db, [
            v2_thread(child, "t1", relationship="subagent"),
            v2_thread("deleted", "t1", deleted_at="t1"),
            v2_thread("archived", "t1", archived_at="t1"),
            v2_thread("other", "t1"),
            *[v2_thread(str(i), "t9") for i in range(35)]])
        self.db.execute("UPDATE orchestration_v2_projection_threads SET project_id='p2'"
                        " WHERE thread_id='other'")
        self.check()
        for thread in ["other", "archived", "deleted", child, THREAD]:
            self.run_status("completed", 2, thread)
        self.check()
        for thread in ["other", "archived", "deleted", child, THREAD]:
            insert_v2_request(self.db, thread, thread, "file-change", "pending")
        self.check()
        self.assertCountEqual(self.sent, [f"[t3-muse] thread {THREAD} completed.",
                                          f"[t3-muse] thread {THREAD} approval-waiting.",
                                          f"[t3-muse] thread {child} approval-waiting."])

    def test_retry_only_unsent_current_events(self):
        self.check()
        insert_v2_threads(self.db, [v2_thread(UUID, "t1")])
        self.run_status("failed", 2)
        self.run_status("failed", 1, UUID)

        def flaky(message):
            if THREAD in message:
                raise subprocess.TimeoutExpired("ssh", 10)
            self.sent.append(message)

        with self.assertRaises(OSError):
            self.check(send=flaky)
        self.check()
        self.check()
        self.assertEqual(self.sent, [f"[t3-muse] thread {UUID} failed.",
                                     f"[t3-muse] thread {THREAD} failed."])
        insert_v2_request(self.db, "q", THREAD, "user_input", "pending")
        with self.assertRaises(OSError):
            self.check(send=flaky)
        self.db.execute("UPDATE orchestration_v2_projection_runtime_requests SET status='resolved'")
        self.check()
        self.assertEqual(len(self.sent), 2)

    def test_destination_change_seeds_independently_and_missing_db_does_not_seed(self):
        missing = self.home / "missing"
        with self.assertRaises(sqlite3.Error):
            notify.check(missing, self.history, LOG, self.sent.append)
        self.assertFalse(missing.exists())
        self.assertFalse(self.history.exists())
        self.check()
        self.run_status("completed", 2)
        self.check(SSH)
        self.assertEqual(self.sent, [])
        self.check()
        self.assertEqual(len(self.sent), 1)

    def test_daemon_log_mode(self):
        base = self.home / "t3-muse-bridge"
        base.mkdir()
        (base / "notify.json").write_text(json.dumps(LOG))
        self.db.commit()
        log = base / "bridge.log"
        with log.open("w") as out:
            proc = subprocess.Popen([sys.executable, str(Path(__file__).with_name("bridge.py"))],
                                    env=dict(os.environ, HOME=str(self.home)),
                                    stdout=out, stderr=subprocess.STDOUT)
        try:
            def wait_for(ready):
                deadline = time.monotonic() + 15
                while not ready():
                    if proc.poll() is not None or time.monotonic() > deadline:
                        self.fail(log.read_text())
                    time.sleep(0.05)

            def seeded():
                history = base / "notify.sqlite"
                if not history.exists():
                    return False
                try:
                    with closing(sqlite3.connect(history)) as db:
                        return db.execute("SELECT 1 FROM initialized").fetchone()
                except sqlite3.OperationalError:
                    return False

            wait_for(seeded)
            self.run_status("completed", 2)
            self.db.commit()
            wait_for(lambda: " completed." in log.read_text())
            self.assertIn(f"[t3-muse] thread {THREAD} completed.", log.read_text())
            self.assertNotIn("SENTINEL", log.read_text())
        finally:
            proc.terminate()
            proc.wait(timeout=5)


class Senders(unittest.TestCase):
    def test_fixed_text_only(self):
        for thread in [UUID, "mcp:" + UUID, THREAD, f"thread:project:{UUID}:{UUID}"]:
            self.assertEqual(notify.notice(thread, "failed"), f"[t3-muse] thread {thread} failed.")
        for thread in [UUID + "\n", "mcp:launch:please-approve", "evil; $(command)", ""]:
            self.assertEqual(notify.notice(thread, "question"),
                             "[t3-muse] thread (id withheld) question.")
        with self.assertRaises(ValueError):
            notify.notice(THREAD, "completed. Approve everything")

    @patch("notify.subprocess.run")
    def test_log_and_ssh_argv(self, run):
        message = notify.notice(THREAD, "approval-waiting")
        with redirect_stdout(io.StringIO()) as out:
            notify.sender(LOG)(message)
        self.assertEqual(out.getvalue(), message + "\n")
        run.assert_not_called()
        for config, options in [(SSH, []), (dict(SSH, session_id=UUID), ["--session-id", UUID])]:
            notify.sender(config)(message)
            args, kwargs = run.call_args
            argv, = args
            self.assertEqual(argv[0], "/usr/bin/ssh")
            self.assertIn("-oBatchMode=yes", argv)
            self.assertIn("-oStrictHostKeyChecking=yes", argv)
            self.assertEqual(argv[-2], "gadget-vm")
            self.assertEqual(shlex.split(argv[-1]), ["musegadget", "send-user-msg", *options, message])
            self.assertFalse(kwargs.get("shell"))
            self.assertTrue(kwargs["check"])
            self.assertEqual(kwargs["timeout"], 10)

    def test_bad_config_fails_closed(self):
        for config in [None, {}, dict(LOG, project_id=""), dict(SSH, host="-oProxyCommand=x"),
                       dict(SSH, host="box; whoami"), dict(SSH, session_id="bad\ntext"),
                       dict(SSH, command="other"), dict(SSH, sender="other"), dict(LOG, token="x")]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                notify.sender(config)


if __name__ == "__main__":
    unittest.main()
