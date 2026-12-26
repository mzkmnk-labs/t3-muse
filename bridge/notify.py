"""Outbound Gadget notifications. Only the daemon reads notify.json at startup."""
import hashlib
import json
import os
import re
import shlex
import sqlite3
import stat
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
# Each state has a titled template and a fallback for missing titles and old rows.
NOTICE_TEXT = {
    "completed": ('"{}" completed.', "A thread completed."),
    "failed": ('"{}" failed.', "A thread failed."),
    "cancelled": ('"{}" was cancelled.', "A thread was cancelled."),
    "question": ('Question from "{}".', "A thread has a question."),
    "question-resolved": ('Question from "{}" resolved.', "A question was resolved."),
    "approval-waiting": ('"{}" is waiting for approval.', "A thread is waiting for approval."),
    "approval-resolved": ('Approval wait for "{}" resolved.', "An approval wait was resolved."),
}
TITLE_LIMIT = 80
TITLE_QUOTES = str.maketrans('"＂“”「」｢｣﹁﹂', "''‘’（）（）（）")
UUID = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
# Keep the validated ID label internal to the queue. Some IDs contain free text.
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
    return " ".join(text.split())[:TITLE_LIMIT].rstrip().translate(TITLE_QUOTES) or None


def notice(state, title=None):
    if state not in NOTICE_TEXT:
        raise ValueError("unknown notification state")
    template, fallback = NOTICE_TEXT[state]
    title = clean_title(title)
    return "[t3-muse] " + (template.format(title) if title else fallback)


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate notification setting")
    return obj


def _owned(info):
    return info.st_uid == os.getuid() and not info.st_mode & 0o022


def load_config(base):
    # This file selects an executable. Require control by the daemon user.
    directory = base.lstat()
    if not stat.S_ISDIR(directory.st_mode) or not _owned(directory):
        raise ValueError("unsafe bridge directory")
    fd = os.open(base / "notify.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not _owned(info):
            raise ValueError("unsafe notification settings")
        data = f.read(16385)
    if len(data) > 16384:
        raise ValueError("notification settings too large")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)


def prepare_private_file(path):
    # Restrict older files before the first titled notice is written.
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not _owned(info) or info.st_nlink != 1:
            raise ValueError("unsafe notification file")
        os.fchmod(fd, 0o600)
    finally:
        os.close(fd)


def sender(config):
    """Build a one-way sender with a fixed subcommand and validated options."""
    if not isinstance(config, dict):
        raise ValueError("expected notification settings")
    # Only omission enables all projects. Never widen a malformed filter.
    if "project_id" in config and not valid_field(config["project_id"]):
        raise ValueError("invalid project_id")
    if config.get("sender") == "log" and set(config) <= {"sender", "project_id"}:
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

    # '-' reads stdin. Keep titles out of both argv and the remote login shell.
    command.append("-")
    if mode == "ssh":
        command = ["/usr/bin/ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
                   "-oClearAllForwardings=yes", "-oForwardAgent=no", host, shlex.join(command)]

    def send(message):
        subprocess.run(command, input=message.encode("utf-8"), stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=10, check=True)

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


def scope_for(config, project):
    # Reuse the original hash per project, even in an all-project subscription.
    # None identifies the destination across projects, never an event's origin.
    return digest(project, config["sender"], config.get("host"), config.get("session_id"))


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS initialized (scope TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS routes (scope TEXT PRIMARY KEY, destination TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS seen (item TEXT PRIMARY KEY, transition TEXT);
        CREATE INDEX IF NOT EXISTS by_transition ON seen(transition);
        CREATE TABLE IF NOT EXISTS observed (
            thread TEXT PRIMARY KEY, updated, waiting INTEGER);
        CREATE TABLE IF NOT EXISTS delivery (
            scope TEXT, transition TEXT PRIMARY KEY, label TEXT, state TEXT, title TEXT);
    """)
    # Preserve legacy labels, rowids (FIFO), scopes and transition keys. NULL
    # selects the generic wording, even if the thread has since been renamed.
    if "title" not in {col[1] for col in db.execute("PRAGMA table_info(delivery)")}:
        db.execute("ALTER TABLE delivery ADD COLUMN title TEXT")


def valid_field(value):
    return isinstance(value, str) and value.isprintable() and bool(value.strip())


def request_states(request):
    if not isinstance(request, dict) or not valid_field(request.get("id")):
        return None
    kind = request.get("kind")
    if kind == t3a.QUESTION_KIND:
        return "question", "question-resolved"
    if isinstance(kind, str) and kind in t3a.APPROVAL_KINDS:
        return "approval-waiting", "approval-resolved"
    return None


class Listener:
    """Reduce full shell snapshots and individual updates to durable facts."""

    def __init__(self, db, config):
        self.db = db
        self.config = config
        self.project = config.get("project_id")
        self.destination = scope_for(config, None)
        self.subscription = scope_for(config, self.project)
        self.first = not self.initialized(self.subscription)
        self.scopes = {}
        self.seeding = set()
        self.ready = False
        self.queued = False

    def initialized(self, scope):
        return self.db.execute("SELECT 1 FROM initialized WHERE scope=?", (scope,)).fetchone()

    def register(self, project):
        if not valid_field(project) or (self.project is not None and project != self.project):
            return None
        if project not in self.scopes:
            scope = self.scopes[project] = scope_for(self.config, project)
            # Map old opaque queue scopes only when the project is known.
            # Never claim an unknown scope just because it has pending rows.
            self.db.execute("INSERT OR IGNORE INTO routes VALUES (?, ?)", (scope, self.destination))
            if self.ready:
                self.db.execute("INSERT OR IGNORE INTO initialized VALUES (?)", (scope,))
                self.queued = True  # A legacy queue may now be routable.
            elif self.first and not self.initialized(scope):
                self.seeding.add(scope)
        return self.scopes[project]

    def seen(self, scope, thread, state, identity):
        key = digest(scope, thread, state, identity)
        return self.db.execute("SELECT 1 FROM seen WHERE item=?", (key,)).fetchone()

    def record(self, row, state, identity, updated):
        # A title edit can bump updatedAt without a new run or request.
        thread = row["id"]
        scope = self.scopes[row["projectId"]]
        if self.seen(scope, thread, state, identity):
            return
        transition = digest(scope, thread, state, updated)
        if scope not in self.seeding and not self.db.execute(
                "SELECT 1 FROM seen WHERE transition=?", (transition,)).fetchone():
            self.db.execute(
                "INSERT INTO delivery (scope, transition, label, state, title) VALUES (?, ?, ?, ?, ?)",
                (scope, transition, public_id(thread), state, clean_title(row.get("title"))))
            self.queued = True
        self.db.execute("INSERT INTO seen VALUES (?, ?)",
                        (digest(scope, thread, state, identity), transition))

    def requests(self, row, since, requests):
        scope = self.scopes[row["projectId"]]
        thread, updated, summary = row["id"], row["updatedAt"], row["pendingRuntimeRequest"]
        states = request_states(summary)
        if states:
            self.record(row, states[0], summary["id"], updated)
        waiting = False
        for request in requests:
            states = request_states(request)
            if not states:
                continue
            opened, resolved = states
            rid = request["id"]
            if request.get("status") == "pending":
                waiting = True
                self.record(row, opened, rid, updated)
            elif request.get("status") == "resolved":
                # A wait can start and finish while the socket is down.
                created = request.get("createdAt")
                if since is not None and valid_field(created) and created > since:
                    self.record(row, opened, rid, created)
                if self.seen(scope, thread, opened, rid):
                    at = request.get("resolvedAt")
                    self.record(row, resolved, rid, at if valid_field(at) else updated)
        return waiting

    def observe(self, row, snapshot):
        if not isinstance(row, dict):
            return
        scope = self.register(row.get("projectId"))
        if scope is None or row.get("archivedAt") or row.get("deletedAt"):
            return
        if (not all(valid_field(row.get(k)) for k in ("id", "updatedAt", "status"))
                or not isinstance(row.get("lineage") or {}, dict)
                or "pendingRuntimeRequest" not in row):
            return
        thread, updated = row["id"], row["updatedAt"]
        key = digest(scope, thread)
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
            if not isinstance(details, dict) or not isinstance(details.get("runtimeRequests"), list):
                return
            waiting = self.requests(row, since, details["runtimeRequests"])
            if gap and not child:
                if not isinstance(details.get("runs"), list):
                    return
                for run in details["runs"]:
                    if (isinstance(run, dict)
                            and all(valid_field(run.get(k)) for k in ("status", "id", "completedAt"))
                            and run["status"] in ENDS and run["completedAt"] > since):
                        self.record(row, run["status"], run["id"], run["completedAt"])
        if not child and status in ENDS and valid_field(row.get("latestRunId")):
            self.record(row, status, row["latestRunId"], updated)
        if previous != (updated, waiting):
            self.db.execute("INSERT OR REPLACE INTO observed VALUES (?, ?, ?)",
                            (key, updated, waiting))

    def consume(self, item):
        if not isinstance(item, dict):
            return
        kind = item.get("kind")
        if kind == "snapshot":
            # Project identity enrichment is also labelled 'snapshot' and
            # carries no thread list to reconcile.
            if "resolvedRepositoryIdentityRoots" in item:
                return
            snapshot = item.get("snapshot")
            if not isinstance(snapshot, dict) or not isinstance(snapshot.get("threads"), list):
                raise ValueError("missing snapshot rows")
            if self.project is not None:
                self.register(self.project)
            elif isinstance(snapshot.get("projects"), list):
                for project in snapshot["projects"]:
                    if isinstance(project, dict):
                        self.register(project.get("id"))
            for row in snapshot["threads"]:
                self.observe(row, snapshot=True)
            # Commit baselines only after the full snapshot. Previously active
            # projects still reconcile their gaps on the first wider snapshot.
            if not self.ready:
                for scope in set(self.scopes.values()) | {self.subscription}:
                    self.db.execute("INSERT OR IGNORE INTO initialized VALUES (?)", (scope,))
                if self.project is None and self.db.execute(
                        "SELECT 1 FROM delivery LEFT JOIN routes USING(scope) "
                        "WHERE routes.scope IS NULL LIMIT 1").fetchone():
                    print("notify: unmapped legacy queue entries retained", flush=True)
                self.seeding.clear()
                self.ready = True
        elif kind == "thread.updated" and item.get("location") == "active":
            if not self.ready:
                raise ValueError("missing initial snapshot")
            self.observe(item.get("thread"), snapshot=False)
        elif kind in ("thread.patched", "snapshot-required"):
            # We requested full rows, so re-subscribe rather than guess.
            raise ValueError("full snapshot required")


def deliver(history, config, send):
    project = config.get("project_id")
    scope = scope_for(config, project)
    # Restrict both old and new deliveries to the selected project, or to
    # the set of project scopes known to belong to this exact destination.
    eligible = ("scope=?" if project is not None else
                "scope IN (SELECT scope FROM routes WHERE destination=?)")
    with closing(sqlite3.connect(history)) as db:
        # Non-printable surrogate escapes fail validation or are stripped from
        # a damaged title. A single invalid byte must not stall the whole queue.
        db.text_factory = lambda raw: raw.decode("utf-8", "surrogateescape")
        # Leave malformed records for inspection without blocking later notices.
        # An actual transmission failure still stops the drain for ordered retry.
        after = 0
        while True:
            row = db.execute("SELECT rowid, transition, state, title FROM delivery "
                             f"WHERE rowid>? AND {eligible} ORDER BY rowid LIMIT 1",
                             (after, scope)).fetchone()
            if not row:
                return
            rowid, transition, state, title = row
            if not valid_field(transition) or state not in NOTICE_TEXT:
                print("notify: skipped invalid queued event", flush=True)
                after = rowid
                continue
            send(notice(state, title))
            with db:
                db.execute("DELETE FROM delivery WHERE transition=?", (transition,))


def send_worker(history, config, send, wake):
    warned = False
    while True:
        wake.wait()
        wake.clear()
        try:
            deliver(history, config, send)
            warned = False
        except Exception as exc:
            if not warned:
                print(f"notify: delivery failed ({type(exc).__name__}), retrying", flush=True)
                warned = True
            time.sleep(RETRY_SECONDS)
            wake.set()


def watch(history, config, wake):
    delay = 1
    while True:
        try:
            with closing(sqlite3.connect(history)) as db, closing(connect()) as ws:
                initialize(db)
                ws.monitor_heartbeat(PING_INTERVAL, PONG_TIMEOUT)
                listener = Listener(db, config)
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
    config = load_config(base)
    send = sender(config)
    history = base / "notify.sqlite"
    prepare_private_file(history)
    if config["sender"] == "log":
        prepare_private_file(base / "bridge.log")
    wake = threading.Event()
    threading.Thread(target=send_worker, args=(history, config, send, wake),
                     name="notify-send", daemon=True).start()
    threading.Thread(target=watch, args=(history, config, wake),
                     name="notify-listen", daemon=True).start()
    print(f"notify: {config['sender']} enabled", flush=True)
    print("notify: single project" if "project_id" in config else "notify: all projects",
          flush=True)
