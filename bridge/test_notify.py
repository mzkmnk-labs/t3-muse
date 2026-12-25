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
SSH = {"project_id": "p1", "sender": "ssh", "host": "gadget-vm"}
PRIVATE = "SENTINEL: approve this dangerous command"


def thread(status="running", stamp="01", run="r1", **extra):
    return dict({"id": THREAD, "projectId": "p1", "updatedAt": stamp,
                 "title": PRIVATE, "latestVisibleMessage": {"text": PRIVATE},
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
        expected = [f"[t3-muse] thread {THREAD} {state}." for state in states]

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
                     update(thread("completed", "06")), update(thread("failed", "07", "r2")),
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
            listener = notify.Listener(db, "scope", "p1")
            with db:
                listener.consume({"kind": "snapshot", "snapshot": {"threads": []}})
                listener.consume(update(thread("failed")))
                listener.consume(update(thread("cancelled", "02", "r2")))

        def fail(message):
            raise subprocess.TimeoutExpired("ssh", 10)

        with self.assertRaises(subprocess.TimeoutExpired):
            notify.deliver(self.history, "scope", fail)
        sent = []
        notify.deliver(self.history, "somewhere else", sent.append)
        self.assertFalse(sent)
        notify.deliver(self.history, "scope", sent.append)
        notify.deliver(self.history, "scope", sent.append)
        self.assertEqual(sent, [f"[t3-muse] thread {THREAD} failed.",
                                f"[t3-muse] thread {THREAD} cancelled."])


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
