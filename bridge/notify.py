"""Optional outbound wake-ups. Only the daemon reads notify.json at startup."""
import hashlib
import json
import re
import shlex
import sqlite3
import subprocess
import threading
import time
from contextlib import closing
from pathlib import Path

import t3a

PING_INTERVAL = 20
PONG_TIMEOUT = 10
RETRY_SECONDS = 30
ENDS = {"completed", "failed", "cancelled"}
STATE_TEXT = {
    "completed": "が完了しました。",
    "failed": "が失敗しました。",
    "cancelled": "がキャンセルされました。",
    "question": "からの質問です。",
    "question-resolved": "の質問が解消しました。",
    "approval-waiting": "が承認待ちです。",
    "approval-resolved": "の承認待ちが解消しました。",
}
TITLE_LIMIT = 80
TITLE_BRACKETS = str.maketrans("「」｢｣﹁﹂", "（）（）（）")
UUID = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
# Some T3 IDs contain user-chosen labels. Never interpolate arbitrary IDs,
# even if they are safe shell arguments.
PUBLIC_ID = re.compile(
    rf"(?:mcp:)?(?:{UUID}|[0-9a-fA-F]{{32,40}})|mcp:launch:[0-9a-f]{{64}}"
    rf"|thread:project:{UUID}:{UUID}|thread:subagent:[0-9a-f]{{16}}"
)


def public_id(thread_id):
    return thread_id if PUBLIC_ID.fullmatch(thread_id) else "(id withheld)"


def clean_title(title):
    """Bound the untrusted display label before storage and before rendering."""
    if not isinstance(title, str):
        return None
    # Collapse line separators and whitespace. Drop controls, including bidi
    # overrides and lone surrogates, so a title cannot split or break a notice.
    text = "".join(c for c in title if c.isprintable() or c.isspace())
    return " ".join(text.split())[:TITLE_LIMIT].rstrip().translate(TITLE_BRACKETS) or None


def notice(thread_id, state, title=None):
    if state not in STATE_TEXT:
        raise ValueError("unknown notification state")
    label = public_id(thread_id)
    title = clean_title(title)
    if title:
        return f"[t3-muse] 「{title}」{STATE_TEXT[state]}(thread {label})"
    return f"[t3-muse] thread {label}{STATE_TEXT[state]}"


def sender(config):
    """Build a one-way sender with a fixed subcommand and validated options."""
    if (not isinstance(config, dict) or not isinstance(config.get("project_id"), str)
            or not config["project_id"].strip()):
        raise ValueError("expected a project_id")
    if config.get("sender") == "log" and set(config) == {"sender", "project_id"}:
        return lambda message: print(message, flush=True)
    mode = config.get("sender")
    keys = {"sender", "project_id", "session_id"}
    if mode == "local" and set(config) <= keys | {"executable"}:
        executable = config.get("executable", "musegadget")
        if "executable" in config and (
                not isinstance(executable, str) or not executable.isprintable()
                or not Path(executable).is_absolute() or executable.endswith(("/", "/."))
                or ".." in Path(executable).parts):
            raise ValueError("expected an absolute musegadget executable path")
    elif mode == "ssh" and set(config) <= keys | {"host"}:
        host = config.get("host")
        if not isinstance(host, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,252}", host):
            raise ValueError("expected an SSH host alias")
        executable = "musegadget"
    else:
        raise ValueError("invalid sender settings")
    command = [executable, "send-user-msg"]
    if "session_id" in config:
        session = config["session_id"]
        if not isinstance(session, str) or not re.fullmatch(UUID, session):
            raise ValueError("expected a side chat UUID")
        command.extend(["--session-id", session])

    def send(message):
        if mode == "local":
            # '-' reads UTF-8 from stdin. Keep the title out of process arguments.
            subprocess.run(
                [*command, "-"], input=message.encode("utf-8"),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=True,
            )
            return
        # ssh passes a single command to the remote login shell.
        subprocess.run(
            ["/usr/bin/ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
             "-oClearAllForwardings=yes", "-oForwardAgent=no", host,
             shlex.join([*command, message])],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=10, check=True,
        )

    return send


def connect():
    # Re-read both on each connection. T3 can move ports and t3a can renew.
    return t3a.WebSocket.connect(*t3a.server_address(), t3a.read_token())


def projection(thread_id, include_runs):
    # Use a short separate connection. Rpc.call consumes unrelated messages,
    # which would lose updates on the subscribed socket.
    fields = ["runtimeRequests"]
    if include_runs:
        fields.append("runs")
    with closing(connect()) as ws:
        return t3a.Rpc(ws).call("orchestration.getThreadProjection", {
            "threadId": thread_id, "fields": fields})


def digest(*values):
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS initialized (scope TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS seen (item TEXT PRIMARY KEY, transition TEXT);
        CREATE INDEX IF NOT EXISTS by_transition ON seen(transition);
        CREATE TABLE IF NOT EXISTS observed (
            thread TEXT PRIMARY KEY, updated, waiting INTEGER);
        CREATE TABLE IF NOT EXISTS delivery (
            scope TEXT, transition TEXT PRIMARY KEY, label TEXT, state TEXT, title TEXT);
    """)
    # Preserve legacy labels, rowids (FIFO), scopes and transition keys. NULL
    # selects the ID-only format, even if the thread has since been renamed.
    if "title" not in {col[1] for col in db.execute("PRAGMA table_info(delivery)")}:
        db.execute("ALTER TABLE delivery ADD COLUMN title TEXT")


def request_states(kind):
    if kind == t3a.QUESTION_KIND:
        return "question", "question-resolved"
    if kind in t3a.APPROVAL_KINDS:
        return "approval-waiting", "approval-resolved"
    return None


class Listener:
    """Reduce full shell snapshots and individual updates to durable facts."""

    def __init__(self, db, scope, project):
        self.db = db
        self.scope = scope
        self.project = project
        self.seed = not db.execute("SELECT 1 FROM initialized WHERE scope=?",
                                   (scope,)).fetchone()
        self.ready = False
        self.queued = False

    def seen(self, thread, state, identity):
        key = digest(self.scope, thread, state, identity)
        return self.db.execute("SELECT 1 FROM seen WHERE item=?", (key,)).fetchone()

    def record(self, row, state, identity, updated):
        # A title edit can bump updatedAt without a new run or request.
        thread = row["id"]
        if self.seen(thread, state, identity):
            return
        transition = digest(self.scope, thread, state, updated)
        if not self.seed and not self.db.execute(
                "SELECT 1 FROM seen WHERE transition=?", (transition,)).fetchone():
            self.db.execute(
                "INSERT INTO delivery (scope, transition, label, state, title) VALUES (?, ?, ?, ?, ?)",
                (self.scope, transition, public_id(thread), state, clean_title(row.get("title"))))
            self.queued = True
        self.db.execute("INSERT INTO seen VALUES (?, ?)",
                        (digest(self.scope, thread, state, identity), transition))

    def requests(self, row, since, requests):
        thread, updated, summary = row["id"], row["updatedAt"], row["pendingRuntimeRequest"]
        if summary:
            states = request_states(summary["kind"])
            if states:
                self.record(row, states[0], summary["id"], updated)
        waiting = False
        for request in requests:
            states = request_states(request["kind"])
            if not states:
                continue
            opened, resolved = states
            rid = request["id"]
            if request["status"] == "pending":
                waiting = True
                self.record(row, opened, rid, updated)
            elif request["status"] == "resolved":
                # A wait can start and finish while the socket is down.
                if since is not None and request["createdAt"] > since:
                    self.record(row, opened, rid, request["createdAt"])
                if self.seen(thread, opened, rid):
                    self.record(row, resolved, rid, request.get("resolvedAt") or updated)
        return waiting

    def observe(self, row, snapshot):
        if row["projectId"] != self.project or row.get("archivedAt") or row.get("deletedAt"):
            return
        thread, updated = row["id"], row["updatedAt"]
        key = digest(self.scope, thread)
        previous = self.db.execute("SELECT updated, waiting FROM observed WHERE thread=?",
                                   (key,)).fetchone()
        since, waiting = previous or (None, False)
        child = (row.get("lineage") or {}).get("relationshipToParent") == "subagent"
        summary = row["pendingRuntimeRequest"]
        status = row["status"]
        # A shell only names one pending request. Check all IDs on waiting
        # updates, when a wait clears, and across a gap in the stream.
        gap = snapshot and since is not None and updated > since
        if summary or waiting or status == "waiting" or gap:
            # Release any write lock from earlier rows before network I/O.
            self.db.commit()
            details = projection(thread, include_runs=gap and not child)
            waiting = self.requests(row, since, details["runtimeRequests"])
            if gap and not child:
                for run in details["runs"]:
                    if run["status"] in ENDS and run.get("completedAt") and run["completedAt"] > since:
                        self.record(row, run["status"], run["id"], run["completedAt"])
        if not child and status in ENDS:
            self.record(row, status, row["latestRunId"], updated)
        if previous != (updated, waiting):
            self.db.execute("INSERT OR REPLACE INTO observed VALUES (?, ?, ?)",
                            (key, updated, waiting))

    def consume(self, item):
        kind = item["kind"]
        if kind == "snapshot":
            # Project identity enrichment is also labelled 'snapshot' and
            # carries no thread list to reconcile.
            if "resolvedRepositoryIdentityRoots" in item:
                return
            for row in item["snapshot"]["threads"]:
                self.observe(row, snapshot=True)
            if self.seed:
                self.db.execute("INSERT INTO initialized VALUES (?)", (self.scope,))
                self.seed = False
            self.ready = True
        elif kind == "thread.updated" and item["location"] == "active":
            if not self.ready:
                raise ValueError("missing initial snapshot")
            self.observe(item["thread"], snapshot=False)
        elif kind in ("thread.patched", "snapshot-required"):
            # We requested full rows, so re-subscribe rather than guess.
            raise ValueError("full snapshot required")


def deliver(history, scope, send):
    with closing(sqlite3.connect(history)) as db:
        while True:
            row = db.execute("SELECT transition, label, state, title FROM delivery "
                             "WHERE scope=? ORDER BY rowid LIMIT 1", (scope,)).fetchone()
            if not row:
                return
            transition, label, state, title = row
            send(notice(label, state, title))
            with db:
                db.execute("DELETE FROM delivery WHERE transition=?", (transition,))


def send_worker(history, scope, send, wake):
    warned = False
    while True:
        wake.wait()
        wake.clear()
        try:
            deliver(history, scope, send)
            warned = False
        except Exception as exc:
            if not warned:
                print(f"notify: delivery failed ({type(exc).__name__}), retrying", flush=True)
                warned = True
            time.sleep(RETRY_SECONDS)
            wake.set()


def watch(history, scope, project, wake):
    delay = 1
    while True:
        try:
            with closing(sqlite3.connect(history)) as db, closing(connect()) as ws:
                initialize(db)
                ws.monitor_heartbeat(PING_INTERVAL, PONG_TIMEOUT)
                listener = Listener(db, scope, project)
                for item in t3a.Rpc(ws).shell_stream():
                    was_ready = listener.ready
                    with db:
                        listener.consume(item)
                    if listener.ready and not was_ready:
                        print("notify: subscribed", flush=True)
                        delay = 1
                        wake.set()  # Includes sends interrupted by daemon restart.
                    elif listener.queued:
                        wake.set()
                    listener.queued = False
        except Exception as exc:
            # Never emit exception text, server payloads or credentials.
            code = exc.code if isinstance(exc, t3a.T3aError) else type(exc).__name__
            print(f"notify: disconnected ({code}), retrying in {delay}s", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, RETRY_SECONDS)


def start(base):
    config = json.loads((base / "notify.json").read_text(encoding="utf-8"))
    send = sender(config)
    scope = digest(config["project_id"], config["sender"],
                   config.get("host"), config.get("session_id"))
    history = base / "notify.sqlite"
    wake = threading.Event()
    threading.Thread(target=send_worker, args=(history, scope, send, wake),
                     name="notify-send", daemon=True).start()
    threading.Thread(target=watch, args=(history, scope, config["project_id"], wake),
                     name="notify-listen", daemon=True).start()
    print(f"notify: {config['sender']} enabled", flush=True)
