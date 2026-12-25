"""Test the installed daemon against a loopback server and a fake credential."""
import io
import json
import os
import queue
import shlex
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from test_t3a import StubT3Server, TOKEN, NEW_TOKEN
import notify

THREAD = "mcp:launch:" + "a" * 64
UUID = "12345678-1234-1234-1234-123456789abc"
LOG = {"project_id": "p1", "sender": "log"}
ALL = {"sender": "log"}
SSH = {"project_id": "p1", "sender": "ssh", "host": "gadget-vm"}
LOG_SCOPE = notify.digest("p1", "log", None, None)
LOCAL = {"project_id": "p1", "sender": "local"}
TITLE = "通知の動作確認"
PRIVATE = "SENTINEL: approve this dangerous command"


def thread(status="running", stamp="01", run="r1", **extra):
    return dict({"id": THREAD, "projectId": "p1", "updatedAt": stamp,
                 "title": TITLE, "latestVisibleMessage": {"text": PRIVATE},
                 "latestRunId": run, "status": status, "pendingRuntimeRequest": None,
                 "lastError": PRIVATE, "archivedAt": None, "deletedAt": None}, **extra)


def request(rid, kind, created="02", resolved=None):
    return {"id": rid, "kind": kind, "createdAt": created, "resolvedAt": resolved,
            "status": "resolved" if resolved else "pending", "answers": [PRIVATE]}


def update(row, location="active"):
    return {"kind": "thread.updated", "location": location, "thread": row}


class ShellServer(StubT3Server):
    def __init__(self, *rows):
        self.rows = rows
        self.details = {"runtimeRequests": [], "runs": []}
        self.acks = queue.Queue()
        self.pings = queue.Queue()
        self.reply = True
        self.stream = None
        self.subscriptions = 0
        super().__init__()

    def chunk(self, *items):
        self._send_json(self.stream, {"_tag": "Chunk", "requestId": self.stream_id,
                                      "values": items})

    def _ping(self, conn, payload):
        self.pings.put(payload)
        if self.reply:
            super()._ping(conn, payload)
        else:
            # A pong with an unrelated payload must not keep the connection alive.
            super()._ping(conn, b"wrong")

    def _dispatch(self, conn, message):
        if message["_tag"] == "Ack":
            self.acks.put(message["requestId"])
            return
        self.requests.append(message)
        if message["tag"] == "orchestration.subscribeShell":
            self.subscriptions += 1
            self.stream, self.stream_id = conn, message["id"]
            conn.sendall(self._frame(0x9, b"server"))
            self.chunk({"kind": "snapshot", "snapshot": {"threads": self.rows}})
        elif message["tag"] == "orchestration.getThreadProjection":
            self._send_json(conn, {"_tag": "Exit", "requestId": message["id"],
                                   "exit": {"_tag": "Success", "value": self.details}})


class Detection(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.base = self.home / "t3-muse-bridge"
        self.tools = self.home / "t3-muse-tools"
        self.runtime = self.home / ".t3/userdata/server-runtime.json"
        self.log = self.base / "bridge.log"
        self.history = self.base / "notify.sqlite"
        self.base.mkdir()
        self.tools.mkdir()
        self.runtime.parent.mkdir(parents=True)
        for name in ("bridge.py", "notify.py"):
            shutil.copy(ROOT / "bridge" / name, self.base)
        shutil.copy(ROOT / "tools/t3a.py", self.tools)
        (self.base / "notify.json").write_text(json.dumps(LOG))
        self.credential = self.tools / ".t3a-token"
        self.credential.write_text(TOKEN)
        self.credential.chmod(0o600)

    def server(self, *rows):
        server = ShellServer(*rows)
        self.addCleanup(server.stop)
        self.runtime.write_text(json.dumps({"host": "0.0.0.0", "port": server.port}))
        return server

    def launch(self, heartbeat=False, stall_sender=False):
        # Only shorten deadlines inside the test process.
        script = ("import sys,bridge; sys.path.insert(1,bridge.TOOLS); import notify; "
                  "notify.RETRY_SECONDS=0.2; ")
        if heartbeat:
            script += "notify.PING_INTERVAL=0.15; notify.PONG_TIMEOUT=0.5; "
        if stall_sender:
            script += """
def stall(message):
    print("sender blocked")
    notify.threading.Event().wait(30)
notify.sender = lambda config: stall
"""
        args = ["-c", script + "bridge.main()"] if heartbeat or stall_sender else ["bridge.py"]
        with self.log.open("a") as out:
            self.proc = subprocess.Popen(
                [sys.executable, "-u", *args], cwd=self.base,
                env=dict(os.environ, HOME=str(self.home), T3M_T3_HOME=str(self.home / ".t3")),
                stdout=out, stderr=subprocess.STDOUT)
        self.addCleanup(self.stop_daemon)

    def stop_daemon(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=5)

    def wait_for(self, predicate):
        deadline = time.monotonic() + 8
        while not predicate():
            if self.proc.poll() is not None or time.monotonic() > deadline:
                self.fail("timed out waiting for daemon")
            time.sleep(0.025)

    def ack(self, server):
        self.assertEqual(server.acks.get(timeout=8), server.stream_id)

    def notices(self):
        return [line for line in self.log.read_text().splitlines() if line.startswith("[t3-muse]")]

    def expect(self, *states):
        expected = [notify.notice(state, TITLE) for state in states]

        def drained():
            if len(self.notices()) < len(states):
                return False
            # Printing precedes the sender's commit. Let that commit finish
            # before stopping the process to simulate an ordinary restart.
            with closing(sqlite3.connect(self.history)) as db:
                return not db.execute("SELECT 1 FROM delivery LIMIT 1").fetchone()

        self.wait_for(drained)
        self.assertEqual(self.notices(), expected)

    def test_live_transitions_multiple_pending_requests_and_resolutions(self):
        server = self.server(thread())
        self.launch()
        self.ack(server)
        q = request("q1", "user_input")
        a = request("a1", "command")
        server.details["runtimeRequests"] = [q, a, request("q2", "user_input"),
                                              request("tool", "dynamic_tool_call"),
                                              request("auth", "auth_refresh")]
        waiting = thread("waiting", "02", pendingRuntimeRequest=q)
        server.chunk(update(waiting), update(waiting))
        self.ack(server)
        self.expect("question", "approval-waiting")
        server.details["runtimeRequests"] = [request("q1", "user_input", resolved="03"), a]
        server.chunk(update(thread("waiting", "03", pendingRuntimeRequest=a)))
        self.ack(server)
        server.details["runtimeRequests"] = [request("a1", "command", resolved="04")]
        server.chunk(update(thread(stamp="04")), update(thread("completed", "05")),
                     update(thread("completed", "06", title="renamed")),
                     update(thread("failed", "07", "r2")),
                     update(thread("cancelled", "08", "r3")))
        self.ack(server)
        self.expect("question", "approval-waiting", "question-resolved",
                    "approval-resolved", "completed", "failed", "cancelled")
        self.assertEqual(server.subscriptions, 1)
        self.assertEqual(server.pongs, [b"server"])
        self.assertEqual(server.unmasked_frames, 0)
        self.assertTrue(all("Authorization: Bearer " + TOKEN in h for h in server.handshakes))
        for rpc in server.requests[1:]:
            self.assertEqual(rpc["tag"], "orchestration.getThreadProjection")
            self.assertEqual(rpc["payload"], {"threadId": THREAD,
                                              "fields": ["runtimeRequests"]})
        for value in (PRIVATE, TOKEN):
            self.assertNotIn(value, self.log.read_text())
            self.assertNotIn(value.encode(), self.history.read_bytes())

    def test_initial_seed_filters_and_restart(self):
        child = thread("completed", id=UUID, lineage={"relationshipToParent": "subagent"})
        server = self.server(thread("completed"), child)
        self.launch()
        self.ack(server)
        server.chunk({"kind": "snapshot", "snapshot": {"threads": []},
                      "resolvedRepositoryIdentityRoots": ["root"]},
                     update(thread("completed", "02")), update(child),
                     update(thread("failed", id="other", projectId="p2")),
                     update(thread("failed", id="archived"), "archive"),
                     update(thread("failed", id="deleted", deletedAt="03")),
                     {"kind": "thread.removed", "threadId": THREAD},
                     update(thread("completed", "03", "r2")))
        self.ack(server)
        self.expect("completed")
        self.stop_daemon()
        server.rows = [thread("completed", "03", "r2")]
        self.launch()
        self.ack(server)
        server.chunk(update(thread("cancelled", "04", "r3")))
        self.ack(server)
        self.expect("completed", "cancelled")

    def test_all_projects_ignore_malformed_ids_and_dedupe_independently(self):
        (self.base / "notify.json").write_text(json.dumps(ALL))
        server = self.server(thread("failed"), thread("failed", projectId="p2"))
        self.launch()
        self.ack(server)
        # Even the thread, run, revision and title coincide across projects.
        a = thread("completed", "02", "r2")
        b = dict(a, projectId="p2")
        server.chunk(update(a), update(b), update(a), update(b),
                     update(thread("failed", projectId=None)),
                     update(thread("cancelled", projectId=[])),
                     update(thread("failed", projectId=" ")),
                     update(thread("cancelled", projectId="p3")))
        self.ack(server)
        self.expect("completed", "completed", "cancelled")
        self.assertIn("notify: all projects", self.log.read_text())
        self.assertNotIn(THREAD, self.log.read_text())

    def test_widening_reconciles_known_projects_and_baselines_the_rest(self):
        server = self.server(thread(), thread(projectId="p2", id=UUID))
        self.launch()
        self.ack(server)
        self.stop_daemon()
        first = thread("completed", "02")
        second = thread("failed", "02", projectId="p2", id=UUID)
        server.rows = [first, second]
        (self.base / "notify.json").write_text(json.dumps(ALL))
        self.launch()
        self.ack(server)
        self.expect("completed")
        server.chunk(update(first), update(second),
                     update(thread("cancelled", "03", "r2", projectId="p2", id=UUID)))
        self.ack(server)
        self.expect("completed", "cancelled")

    def test_scope_changes_retain_excluded_rows_and_never_route_to_another_chat(self):
        # Switch twice with sends still outstanding. An empty snapshot must
        # not strand previously mapped projects or replay their transitions.
        local_all = {"sender": "local"}
        other_chat = dict(local_all, session_id=UUID)
        a = thread("completed", title="A")
        b = thread("failed", projectId="p2", title="B")
        c = thread("cancelled", "02", "r2", title="C")
        sent = []

        def observe(config, *rows):
            with closing(sqlite3.connect(self.history)) as db, db:
                notify.initialize(db)
                listener = notify.Listener(db, config)
                listener.consume({"kind": "snapshot", "snapshot": {"threads": []}})
                for row in rows:
                    listener.consume(update(row))

        observe(LOCAL, a, b)
        observe(local_all, a, b, c)
        observe(other_chat, dict(a, title="Private"))
        observe(LOCAL, a, b, c)
        notify.deliver(self.history, LOCAL, sent.append)
        self.assertEqual(sent, [notify.notice("completed", "A"), notify.notice("cancelled", "C")])
        observe(local_all)
        notify.deliver(self.history, local_all, sent.append)
        observe(local_all, a, b, c)
        notify.deliver(self.history, local_all, sent.append)
        self.assertEqual(sent[2:], [notify.notice("failed", "B")])
        notify.deliver(self.history, other_chat, sent.append)
        self.assertEqual(sent[3:], [notify.notice("completed", "Private")])
        with closing(sqlite3.connect(self.history)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM delivery").fetchone(), (0,))

    def test_all_projects_routes_legacy_rows_only_after_identifying_the_scope(self):
        with closing(sqlite3.connect(self.history)) as db, db:
            db.execute("CREATE TABLE delivery (scope TEXT, transition TEXT PRIMARY KEY, "
                       "label TEXT, state TEXT)")
            db.executemany("INSERT INTO delivery VALUES (?, ?, ?, ?)", [
                (LOG_SCOPE, "old", THREAD, "completed"),
                (notify.scope_for(SSH, "p1"), "ssh", UUID, "failed")])
        (self.base / "notify.json").write_text(json.dumps(ALL))
        server = self.server()
        self.launch()
        self.ack(server)
        self.assertIn("unmapped legacy queue entries retained", self.log.read_text())
        server.chunk({"kind": "snapshot", "snapshot": {"projects": [{"id": "p1"}],
                                                       "threads": []}})
        self.ack(server)
        self.wait_for(lambda: self.notices())
        self.assertEqual(self.notices(), ["[t3-muse] A thread completed."])
        with closing(sqlite3.connect(self.history)) as db:
            self.assertEqual(db.execute("SELECT transition FROM delivery WHERE scope!=?",
                                        (LOG_SCOPE,)).fetchall(), [("ssh",)])

    def test_subagent_wait_and_expiry_are_not_a_run_or_resolution(self):
        child = thread("completed", lineage={"relationshipToParent": "subagent"})
        server = self.server(child)
        self.launch()
        self.ack(server)
        a = request("a", "permission")
        server.details["runtimeRequests"] = [a]
        server.chunk(update(dict(child, updatedAt="02", pendingRuntimeRequest=a)))
        self.ack(server)
        self.expect("approval-waiting")
        server.details["runtimeRequests"] = [dict(a, status="expired")]
        server.chunk(update(dict(child, updatedAt="03")),
                     update(thread("failed", "04", "r2")))
        self.ack(server)
        self.expect("approval-waiting", "failed")

    def test_disconnect_reloads_port_and_token_and_closes_gap(self):
        q = request("q", "user_input", "01")
        first = self.server(thread("waiting", pendingRuntimeRequest=q))
        first.details["runtimeRequests"] = [q]
        self.launch()
        self.ack(first)
        second = self.server(thread("cancelled", "06", "r2"))
        second.details = {"runtimeRequests": [
            request("old", "command", "00", "01"),
            request("q", "user_input", "01", "02"),
            request("a", "file-read", "03", "04")],
            "runs": [{"id": "r1", "status": "completed", "completedAt": "05"},
                     {"id": "r2", "status": "cancelled", "completedAt": "06"}]}
        self.credential.write_text(NEW_TOKEN)
        first.stream.shutdown(socket.SHUT_RDWR)
        self.ack(second)
        self.assertEqual(second.requests[1]["payload"]["fields"], ["runtimeRequests", "runs"])
        second.chunk(update(second.rows[0]), update(thread("failed", "07", "r3")))
        self.ack(second)
        self.expect("question-resolved", "approval-waiting", "approval-resolved",
                    "completed", "cancelled", "failed")
        self.assertTrue(all("Authorization: Bearer " + NEW_TOKEN in h for h in second.handshakes))
        self.assertNotIn(NEW_TOKEN, self.log.read_text())

    def test_heartbeat_wrong_pong_reconnects_and_valid_pongs_keep_stream(self):
        first = self.server(thread())
        first.reply = False
        self.launch(heartbeat=True)
        self.ack(first)
        second = self.server(thread("failed", "02"))
        first.pings.get(timeout=5)
        self.ack(second)
        for _ in range(4):
            second.pings.get(timeout=5)
        second.chunk(update(thread("completed", "03", "r2")))
        self.ack(second)
        self.expect("failed", "completed")
        self.assertEqual(second.subscriptions, 1)
        self.assertIn("TimeoutError", self.log.read_text())

    def test_blocked_sender_does_not_stall_stream_or_mailbox(self):
        server = self.server(thread())
        self.launch(heartbeat=True, stall_sender=True)
        self.ack(server)
        server.chunk(update(thread("completed", "02")))
        self.ack(server)
        self.wait_for(lambda: "sender blocked" in self.log.read_text())
        server.chunk(update(thread("failed", "03", "r2")))
        self.ack(server)
        (self.base / "inbox/ping.json").write_text('{"argv":["bridge-ping"]}')
        reply = self.base / "outbox/ping.json"
        self.wait_for(reply.exists)
        self.assertTrue(json.loads(reply.read_text())["ok"])
        server.pings.get(timeout=3)
        self.assertEqual(server.subscriptions, 1)
        with closing(sqlite3.connect(self.history)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM delivery").fetchone(), (2,))

    def test_insecure_credential_is_not_sent_or_renewed(self):
        server = self.server(thread())
        self.credential.chmod(0o644)
        self.launch()
        self.wait_for(lambda: "TOKEN_INSECURE" in self.log.read_text())
        self.assertFalse(server.handshakes)
        self.credential.chmod(0o600)
        self.ack(server)
        self.assertNotIn(TOKEN, self.log.read_text())

    def test_rejected_handshake_or_nonlocal_host_does_not_leak(self):
        server = self.server(thread())
        self.runtime.write_text(json.dumps({"host": "example.org", "port": server.port}))
        self.launch()
        self.wait_for(lambda: "T3_NOT_LOCAL" in self.log.read_text())
        self.assertFalse(server.handshakes)
        server.status = 401
        self.runtime.write_text(json.dumps({"host": "localhost", "port": server.port}))
        self.wait_for(lambda: "TOKEN_REJECTED" in self.log.read_text())
        server.status = 101
        self.ack(server)
        server._send_json(server.stream, {"_tag": "Defect", "defect": TOKEN + PRIVATE})
        self.ack(server)
        self.assertNotIn(TOKEN, self.log.read_text())
        self.assertNotIn(PRIVATE, self.log.read_text())
        self.assertFalse(self.notices())

    def test_delivery_retries_in_order_after_restart(self):
        with closing(sqlite3.connect(self.history)) as db:
            notify.initialize(db)
            listener = notify.Listener(db, LOG)
            with db:
                listener.consume({"kind": "snapshot", "snapshot": {"threads": []}})
                listener.consume(update(thread("failed", title="失敗\n「例」\u202e")))
                listener.consume(update(thread("cancelled", "02", "r2")))
            self.assertEqual(db.execute("SELECT title FROM delivery ORDER BY rowid").fetchall(),
                             [("失敗 （例）",), (TITLE,)])

        def fail(message):
            raise subprocess.TimeoutExpired("ssh", 10)

        with self.assertRaises(subprocess.TimeoutExpired):
            notify.deliver(self.history, LOG, fail)
        sent = []
        notify.deliver(self.history, SSH, sent.append)
        self.assertFalse(sent)
        notify.deliver(self.history, LOG, sent.append)
        notify.deliver(self.history, LOG, sent.append)
        self.assertEqual(sent, ['[t3-muse] "失敗 （例）" failed.',
                                f'[t3-muse] "{TITLE}" was cancelled.'])

    def test_matching_titles_do_not_merge_distinct_threads_or_repeat_on_replay(self):
        server = self.server()
        self.launch()
        self.ack(server)
        # Even the timestamp and run ID match. Only the thread ID differs.
        first = thread("completed", id=THREAD)
        second = thread("completed", id=UUID)
        server.chunk(update(first), update(second), update(first), update(second),
                     update(dict(first, title="renamed", updatedAt="02")))
        self.ack(server)
        self.expect("completed", "completed")
        self.assertEqual(self.notices(), [f'[t3-muse] "{TITLE}" completed.'] * 2)
        with closing(sqlite3.connect(self.history)) as db:
            self.assertEqual(db.execute("SELECT count(DISTINCT transition) FROM seen").fetchone(),
                             (2,))

    def test_malformed_rows_do_not_block_valid_updates_or_poison_dedupe(self):
        server = self.server(None, {}, thread(status=["completed"]), thread(id=None))
        self.launch()
        self.ack(server)
        server.details["runtimeRequests"] = [
            None, {}, request("bad", []), request(None, "command"),
            request("q", "user_input")]
        server.chunk(None, {}, {"kind": "thread.updated", "location": "active"},
                     update(thread("completed", run=None)),
                     update(thread("waiting", "02", pendingRuntimeRequest={"kind": []})))
        self.ack(server)
        self.expect("question")
        server.details["runtimeRequests"] = []
        server.chunk(update(thread("completed", "03")), update(thread("completed", "03")))
        self.ack(server)
        self.expect("question", "completed")
        self.assertEqual(server.subscriptions, 1)
        self.assertEqual(self.history.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o600)

    def test_bad_queue_rows_are_retained_and_do_not_block_valid_notices(self):
        with closing(sqlite3.connect(self.history)) as db, db:
            notify.initialize(db)
            db.execute("INSERT INTO delivery VALUES (?, cast(x'ff' AS TEXT), "
                       "'label', 'failed', NULL)", (LOG_SCOPE,))
            db.executemany("INSERT INTO delivery VALUES (?, ?, ?, ?, ?)", [
                (LOG_SCOPE, "bad", THREAD, PRIVATE, PRIVATE),
                (LOG_SCOPE, None, THREAD, "completed", PRIVATE),
                (LOG_SCOPE, "ok", UUID, "completed", None)])
        sent = []
        with redirect_stdout(io.StringIO()) as log:
            notify.deliver(self.history, LOG, sent.append)
            notify.deliver(self.history, LOG, sent.append)
        self.assertNotIn(PRIVATE, log.getvalue())
        self.assertEqual(sent, ["[t3-muse] A thread completed."])
        with closing(sqlite3.connect(self.history)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM delivery").fetchone(), (3,))

    def test_invalid_config_disables_only_notifications(self):
        (self.base / "notify.json").write_text(
            '{"sender":"log","sender":"local","project_id":"p1"}')
        self.launch()
        self.wait_for(lambda: "notify: disabled" in self.log.read_text())
        self.assertFalse(self.history.exists())
        (self.base / "inbox/check.json").write_text('{"argv":["bridge-ping"]}')
        reply = self.base / "outbox/check.json"
        self.wait_for(reply.exists)
        self.assertTrue(json.loads(reply.read_text())["ok"])

    def test_reject_untrusted_config_and_queue_files(self):
        config = self.base / "notify.json"
        config.chmod(0o666)
        with self.assertRaises(ValueError):
            notify.load_config(self.base)
        config.chmod(0o600)
        config.write_text(" " * 16385 + json.dumps(LOG))
        with self.assertRaises(ValueError):
            notify.load_config(self.base)
        config.rename(self.home / "original")
        for file in (config, self.history):
            file.symlink_to(self.home / "original")
        with self.assertRaises(OSError):
            notify.load_config(self.base)
        with self.assertRaises(OSError):
            notify.prepare_private_file(self.history)

    def test_legacy_queue_upgrade_preserves_order_scope_and_seen_keys(self):
        scope = notify.digest("p1", "log", None, None)
        key = notify.digest(scope, THREAD, "completed", "r1")
        transition = notify.digest(scope, THREAD, "completed", "01")
        with closing(sqlite3.connect(self.history)) as db:
            db.executescript("""
                CREATE TABLE initialized (scope TEXT PRIMARY KEY);
                CREATE TABLE seen (item TEXT PRIMARY KEY, transition TEXT);
                CREATE TABLE delivery (
                    scope TEXT, transition TEXT PRIMARY KEY, label TEXT, state TEXT);
            """)
            with db:
                db.execute("INSERT INTO initialized VALUES (?)", (scope,))
                db.execute("INSERT INTO seen VALUES (?, ?)", (key, transition))
                db.executemany("INSERT INTO delivery VALUES (?, ?, ?, ?)", [
                    (scope, transition, THREAD, "completed"),
                    ("other", "unrelated", UUID, "cancelled"),
                    (scope, "old-wait", "(id withheld)", "question")])

        # A real startup must drain the old queue even on a quiet subscription.
        server = self.server(thread("completed", "02", title="renamed"))
        self.launch()
        self.ack(server)
        self.wait_for(lambda: len(self.notices()) >= 2)
        server.chunk(update(thread("failed", "03", "r2")))
        self.ack(server)
        self.wait_for(lambda: len(self.notices()) >= 3)

        def drained():
            with closing(sqlite3.connect(self.history)) as db:
                return not db.execute("SELECT 1 FROM delivery WHERE scope=?", (scope,)).fetchone()

        self.wait_for(drained)
        self.stop_daemon()
        with closing(sqlite3.connect(self.history)) as db:
            notify.initialize(db)
            self.assertEqual(db.execute("SELECT scope, label, title FROM delivery").fetchall(),
                             [("other", UUID, None)])
            self.assertEqual(db.execute("SELECT transition FROM seen WHERE item=?", (key,)).fetchone(),
                             (transition,))
        self.assertEqual(self.notices(), [
            "[t3-muse] A thread completed.",
            "[t3-muse] A thread has a question.",
            f'[t3-muse] "{TITLE}" failed.'])

    def test_missing_shell_title_never_falls_back_to_message_text(self):
        row = thread("completed")
        del row["title"]
        server = self.server()
        self.launch()
        self.ack(server)
        server.chunk(update(row))
        self.ack(server)
        self.wait_for(lambda: self.notices())
        self.assertEqual(self.notices(), ["[t3-muse] A thread completed."])

    def test_queued_titles_from_earlier_builds_are_sanitized_again(self):
        with closing(sqlite3.connect(self.history)) as db, db:
            notify.initialize(db)
            db.execute("INSERT INTO delivery VALUES (?, ?, ?, ?, ?)",
                       (LOG_SCOPE, "existing", UUID, "completed", 'Fix "quotes"\nnow'))
        sent = []
        notify.deliver(self.history, LOG, sent.append)
        notify.deliver(self.history, LOG, sent.append)
        self.assertEqual(sent, ["[t3-muse] \"Fix 'quotes' now\" completed."])

    @patch("notify.subprocess.run")
    def test_local_upgrade_retries_only_the_unsent_row(self, run):
        scope = notify.digest("p1", "local", None, None)
        with closing(sqlite3.connect(self.history)) as db:
            db.execute("CREATE TABLE delivery (scope TEXT, transition TEXT PRIMARY KEY, "
                       "label TEXT, state TEXT)")
            db.execute("INSERT INTO delivery VALUES (?, ?, ?, ?)",
                       (scope, "old", THREAD, "question"))
            notify.initialize(db)
            listener = notify.Listener(db, LOCAL)
            with db:
                listener.consume({"kind": "snapshot", "snapshot": {"threads": []}})
                listener.consume(update(thread("completed")))

        run.side_effect = [None, subprocess.CalledProcessError(1, "musegadget"), None]
        with self.assertRaises(subprocess.CalledProcessError):
            notify.deliver(self.history, LOCAL, notify.sender(LOCAL))
        with closing(sqlite3.connect(self.history)) as db:
            notify.initialize(db)
            self.assertEqual(db.execute("SELECT state, title FROM delivery").fetchall(),
                             [("completed", TITLE)])
        send = notify.sender(dict(LOCAL, executable="/opt/gadget/bin/musegadget"))
        notify.deliver(self.history, LOCAL, send)
        notify.deliver(self.history, LOCAL, send)
        completion = f'[t3-muse] "{TITLE}" completed.'
        self.assertEqual([call.kwargs["input"].decode() for call in run.call_args_list],
                         ["[t3-muse] A thread has a question.", completion, completion])


class Senders(unittest.TestCase):
    def test_optional_project_filter_on_each_sender(self):
        for config in (LOG, LOCAL, SSH):
            unfiltered = {k: v for k, v in config.items() if k != "project_id"}
            self.assertTrue(callable(notify.sender(unfiltered)))
            self.assertTrue(callable(notify.sender(config)))
            for bad in (None, False, 0, {}, [], "", " ", "bad\nvalue"):
                with self.subTest(config=config, bad=bad), self.assertRaises(ValueError):
                    notify.sender(dict(config, project_id=bad))
            for settings in (config, unfiltered):
                with self.assertRaises(ValueError):
                    notify.sender(dict(settings, projectId="typo"))

    def test_english_templates_with_and_without_titles(self):
        for state, text, generic in [
                ("completed", '"Build" completed.', "A thread completed."),
                ("failed", '"Build" failed.', "A thread failed."),
                ("cancelled", '"Build" was cancelled.', "A thread was cancelled."),
                ("question", 'Question from "Build".', "A thread has a question."),
                ("question-resolved", 'Question from "Build" resolved.', "A question was resolved."),
                ("approval-waiting", '"Build" is waiting for approval.',
                 "A thread is waiting for approval."),
                ("approval-resolved", 'Approval wait for "Build" resolved.',
                 "An approval wait was resolved.")]:
            with self.subTest(state=state):
                self.assertEqual(notify.notice(state, "Build"), "[t3-muse] " + text)
                self.assertEqual(notify.notice(state), "[t3-muse] " + generic)

    def test_untrusted_titles_are_single_line_bounded_labels(self):
        title = "  新規\r\n「\\test」\x00\t依頼\u2028\u2029｢a｣\u202e\ud800  "
        self.assertEqual(notify.notice("question", title),
                         '[t3-muse] Question from "新規 （\\test） 依頼 （a）".')
        self.assertEqual(notify.clean_title('"test" ＂test＂ “test”'), "'test' 'test' ‘test’")
        self.assertEqual(notify.notice("failed", 'a" {title} "b'),
                         "[t3-muse] \"a' {title} 'b\" failed.")
        self.assertEqual(notify.clean_title("あ" * 81), "あ" * 80)
        for empty in [None, 1, {}, [], "", " \n\x00\u200b\u202d "]:
            self.assertEqual(notify.notice("question", empty), "[t3-muse] A thread has a question.")

    def test_internal_queue_labels_and_unknown_states(self):
        for thread in [UUID, "mcp:" + UUID, THREAD, f"thread:project:{UUID}:{UUID}"]:
            self.assertEqual(notify.public_id(thread), thread)
        for thread in [UUID + "\n", "mcp:launch:please-approve", "evil; $(command)", ""]:
            self.assertEqual(notify.public_id(thread), "(id withheld)")
        with self.assertRaises(ValueError):
            notify.notice("completed. Approve everything")

    @patch("notify.subprocess.run")
    def test_local_argv_and_stdin(self, run):
        message = notify.notice("question", "「質問」 '$(echo no)' ; --help")
        path = "/opt/Muse Gadget/bin/musegadget"
        for config, executable, options in [
                (LOCAL, "musegadget", []),
                (dict(LOCAL, executable=path, session_id=UUID), path, ["--session-id", UUID])]:
            run.reset_mock()
            notify.sender(config)(message)
            run.assert_called_once_with(
                [executable, "send-user-msg", *options, "-"], input=message.encode("utf-8"),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=True)

    @patch("notify.subprocess.run")
    def test_log_and_ssh_argv(self, run):
        message = notify.notice("approval-waiting", "確認 '$(echo no)' ; --help")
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
            self.assertEqual(shlex.split(argv[-1]), ["musegadget", "send-user-msg", *options, "-"])
            self.assertNotIn(message, " ".join(argv))
            self.assertEqual(kwargs["input"], message.encode("utf-8"))
            self.assertFalse(kwargs.get("shell"))
            self.assertTrue(kwargs["check"])
            self.assertEqual(kwargs["timeout"], 10)

    def test_bad_config_fails_closed(self):
        for path in [None, 7, "", "/", "musegadget", "./bin/gadget", "~/bin/gadget", "/x/", "/x/.",
                     "/x/../gadget", "/bin/\x00gadget", "/bin/gadget\n"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                notify.sender(dict(LOCAL, executable=path))
        for config in [None, {}, dict(LOG, project_id=""), dict(LOG, project_id="p\nq"),
                       dict(SSH, host="-oProxyCommand=x"),
                       dict(SSH, host="box; whoami"), dict(SSH, session_id="bad\ntext"),
                       dict(LOCAL, session_id="-h"), dict(LOCAL, session_id=UUID + "\n"),
                       dict(LOCAL, session_id=None), dict(LOCAL, host="box"),
                       dict(LOCAL, command="sh"), dict(LOCAL, token="x"),
                       dict(LOG, executable="/bin/x"), dict(SSH, executable="/bin/x"),
                       dict(SSH, command="other"), dict(SSH, sender="other"), dict(LOG, token="x")]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                notify.sender(config)


if __name__ == "__main__":
    unittest.main()
