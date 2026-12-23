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

POLL_SECONDS = 5
RETRY_SECONDS = 30
STATES = {"completed", "failed", "question", "approval-waiting"}
UUID = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
# Some T3 IDs contain user-chosen labels. Never interpolate arbitrary IDs,
# even if they are safe shell arguments.
PUBLIC_ID = re.compile(
    rf"(?:mcp:)?(?:{UUID}|[0-9a-fA-F]{{32,40}})|mcp:launch:[0-9a-f]{{64}}"
    rf"|thread:project:{UUID}:{UUID}|thread:subagent:[0-9a-f]{{16}}"
)


def notice(thread_id, state):
    if state not in STATES:
        raise ValueError("unknown notification state")
    label = thread_id if PUBLIC_ID.fullmatch(thread_id) else "(id withheld)"
    return f"[t3-muse] thread {label} {state}."


def sender(config):
    """Return a one-way sender. No executable or command template in config."""
    if (not isinstance(config, dict) or not isinstance(config.get("project_id"), str)
            or not config["project_id"].strip()):
        raise ValueError("expected a project_id")
    if config.get("sender") == "log" and set(config) == {"sender", "project_id"}:
        return lambda message: print(message, flush=True)
    if config.get("sender") != "ssh" or set(config) - {
            "sender", "project_id", "host", "session_id"}:
        raise ValueError("invalid sender settings")
    host = config.get("host")
    if not isinstance(host, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,252}", host):
        raise ValueError("expected an SSH host alias")
    command = ["musegadget", "send-user-msg"]
    if "session_id" in config:
        session = config["session_id"]
        if not isinstance(session, str) or not re.fullmatch(UUID, session):
            raise ValueError("expected a side chat UUID")
        command.extend(["--session-id", session])

    def send(message):
        # ssh passes a single command to the remote login shell.
        subprocess.run(
            ["/usr/bin/ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
             "-oClearAllForwardings=yes", "-oForwardAgent=no", host,
             shlex.join([*command, message])],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=10, check=True,
        )

    return send


def snapshot(path, project_id):
    """Read only v2 event metadata, including uncheckpointed WAL commits."""
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only = ON")
        rows = db.execute("""
            SELECT t.thread_id, t.updated_at, r.run_id, r.status,
                   p.runtime_request_id, p.kind,
                   CASE WHEN json_valid(t.payload_json) THEN
                     json_extract(t.payload_json, '$.lineage.relationshipToParent')
                   END = 'subagent'
            FROM orchestration_v2_projection_threads t
            LEFT JOIN orchestration_v2_projection_runtime_requests p
              ON p.thread_id = t.thread_id AND p.status = 'pending'
            LEFT JOIN orchestration_v2_projection_runs r ON r.run_id = (
                SELECT x.run_id FROM orchestration_v2_projection_runs x
                WHERE x.thread_id = t.thread_id ORDER BY x.ordinal DESC LIMIT 1)
            WHERE t.project_id = ? AND t.archived_at IS NULL AND t.deleted_at IS NULL
        """, (project_id,)).fetchall()

    # Pending requests take precedence. Match t3r's treatment of subagents.
    for thread, updated, run, status, request, kind, child in rows:
        if request is not None:
            state = "question" if kind == "user_input" else "approval-waiting"
            yield thread, state, updated, request
        elif not child and status in ("completed", "failed"):
            yield thread, status, updated, run


def digest(*values):
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def check(path, history, config, send):
    """Seed silently once per destination. Commit each success before the next send."""
    events = list(snapshot(path, config["project_id"]))
    scope = digest(config["project_id"], config["sender"],
                   config.get("host"), config.get("session_id"))
    with closing(sqlite3.connect(history)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS initialized (scope TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS seen (item TEXT PRIMARY KEY, transition TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS by_transition ON seen(transition)")
        first = not db.execute("SELECT 1 FROM initialized WHERE scope=?", (scope,)).fetchone()
        failed = set()
        for thread, state, updated, identity in events:
            # A title edit can bump updated_at without a new run or request.
            item = digest(scope, thread, state, identity)
            if db.execute("SELECT 1 FROM seen WHERE item=?", (item,)).fetchone():
                continue
            transition = digest(scope, thread, state, updated)
            if transition in failed:
                continue
            if not first and not db.execute(
                    "SELECT 1 FROM seen WHERE transition=?", (transition,)).fetchone():
                try:
                    send(notice(thread, state))
                except (OSError, subprocess.SubprocessError):
                    failed.add(transition)
                    continue
            db.execute("INSERT INTO seen VALUES (?, ?)", (item, transition))
            if not first:
                db.commit()
        if first:
            db.execute("INSERT INTO initialized VALUES (?)", (scope,))
            db.commit()
        if failed:
            raise OSError("notification delivery failed")


def watch(path, history, config, send):
    warned = False
    while True:
        try:
            check(path, history, config, send)
        except Exception as exc:
            # Never log CLI output, DB values or config. The mailbox keeps running.
            if not warned:
                print(f"notify: {type(exc).__name__}, retrying in {RETRY_SECONDS}s", flush=True)
                warned = True
            time.sleep(RETRY_SECONDS)
        else:
            if warned:
                print("notify: checks resumed", flush=True)
                warned = False
            time.sleep(POLL_SECONDS)


def start(base):
    config = json.loads((base / "notify.json").read_text(encoding="utf-8"))
    send = sender(config)
    path = Path.home() / ".t3/userdata/statev2.sqlite"
    threading.Thread(target=watch, args=(path, base / "notify.sqlite", config, send),
                     name="notify", daemon=True).start()
    print(f"notify: {config['sender']} enabled", flush=True)
