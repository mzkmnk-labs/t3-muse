#!/usr/bin/env python3
"""Smoke test for bridge.py: ping round-trip and allowlist rejection."""
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bridge

UUID = "0f8fad5b-d9cb-469f-a165-70867728950e"


def thread_id_commands(tid: str) -> list:
    return [["python3", "t3w.py", "show", tid],
            ["python3", "t3w.py", "send", tid, "hi"]]


def check_thread_id_validation() -> None:
    accepted = [
        UUID, UUID.upper(), "a" * 32, "a" * 40,
        f"mcp:{UUID}", f"mcp:{UUID.upper()}",
        "mcp:" + "a" * 32, "mcp:" + "a" * 40,
    ]
    rejected = [
        # mcp: with a non-uuid suffix, or one outside the length bounds
        "mcp:", "mcp:not-a-thread-id", "mcp:" + "g" * 36,
        "mcp:" + "a" * 31, "mcp:" + "a" * 41, "a" * 31, "a" * 41,
        # anything but the exact prefix
        f"http:{UUID}", f"MCP:{UUID}", f"mcp:mcp:{UUID}", f":{UUID}", "",
        # spaces and shell metacharacters, with and without the prefix
        f"{UUID} x", f"mcp:{UUID} x", f"mcp: {UUID}", f" mcp:{UUID}",
        f"{UUID};ls", f"mcp:{UUID};ls", f"mcp;{UUID}",
        f"{UUID}\n", f"mcp:{UUID}\n",
    ]
    for tid in accepted:
        for argv in thread_id_commands(tid):
            assert bridge.validate(argv) is None, argv
    for tid in rejected:
        for argv in thread_id_commands(tid):
            assert "valid thread id" in (bridge.validate(argv) or ""), argv


def check_renew_validation() -> None:
    assert bridge.validate(["python3", "t3a.py", "renew"]) is None
    for extra in (["extra"], ["--ttl", "1d"], [""], ["--user-approved"]):
        err = bridge.validate(["python3", "t3a.py", "renew", *extra])
        assert "takes no arguments" in (err or ""), extra


def main() -> None:
    check_thread_id_validation()
    check_renew_validation()

    root = Path(tempfile.mkdtemp(prefix="bridge-test-"))
    home = root / "home"
    base = home / "t3-muse-bridge"
    for name in ("inbox", "outbox", "done"):
        (base / name).mkdir(parents=True)
    # Only the trusted daemon environment selects installations. All test
    # tools and data live under an isolated home.
    env = dict(os.environ, HOME=str(home))
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
    for key in ("T3M_DB", "T3M_T3_HOME", "T3M_T3CLI"):
        env.pop(key, None)
    t3_home = home / ".t3"
    (t3_home / "userdata").mkdir(parents=True)
    (t3_home / "bin").mkdir()
    bridge = Path(__file__).with_name("bridge.py")
    proc = subprocess.Popen(
        [sys.executable, str(bridge)], env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        def roundtrip(req: dict, filename=None) -> dict:
            rid = filename or req["id"]
            (base / "inbox" / f"{rid}.json").write_text(json.dumps(req))
            out = base / "outbox" / f"{rid}.json"
            deadline = time.time() + 15
            while time.time() < deadline:
                if out.exists():
                    return json.loads(out.read_text())
                if proc.poll() is not None:
                    raise AssertionError(
                        "bridge exited early: " + (proc.stdout.read() or ""))
                time.sleep(0.1)
            raise AssertionError(f"no result for {rid}")

        r = roundtrip({"id": "t-ping", "argv": ["bridge-ping"]})
        assert r["ok"] and r["exit_code"] == 0, r
        assert "pong" in r["stdout"], r

        assert not (base / "notify.sqlite").exists()
        for cmd in (["musegadget", "send-user-msg", "hello"], ["python3", "notify.py"]):
            r = roundtrip({"id": "t-" + cmd[0], "argv": cmd})
            assert not r["ok"] and "allowlist" in r["error"], r

        # Requests cannot choose the CLI, change the runtime or read a different DB.
        for key, tool, action in (("T3M_T3CLI", "t3w.py", "list"),
                                  ("T3M_T3_HOME", "t3a.py", "pending"),
                                  ("T3M_DB", "t3r.py", "health")):
            r = roundtrip({"id": "t-" + key, "argv": ["python3", tool, action],
                           "env": {key: "/ignored"}})
            assert not r["ok"] and "environment" in r["error"], r

        # Never follow an existing symlink when publishing a result.
        marker = base / "untouched"
        marker.write_text("original")
        (base / "outbox/.t-safe.tmp").symlink_to(marker)
        r = roundtrip({"id": "t-safe", "argv": ["bridge-ping"]})
        assert r["ok"] and marker.read_text() == "original"
        assert (base / "outbox/t-safe.json").stat().st_mode & 0o777 == 0o600

        for i, bad_id in enumerate(("x" * 251, "\ud800")):
            r = roundtrip({"id": bad_id, "argv": ["bridge-ping"]}, filename=f"bad-id-{i}")
            assert not r["ok"] and "invalid request id" in r["error"], r

        # A link in the inbox must never stand in for a request.
        marker.write_text(json.dumps({"argv": ["bridge-ping"]}))
        (base / "inbox/symlink.json").symlink_to(marker)
        assert roundtrip({"id": "t-after-link", "argv": ["bridge-ping"]})["ok"]
        assert not json.loads((base / "outbox/symlink.json").read_text())["ok"]

        # Neither results nor archived requests can replace the daemon config.
        r = roundtrip({"id": "../notify", "argv": ["bridge-ping"], "sender": "ssh"},
                      filename="escape")
        assert not r["ok"] and not (base / "notify.json").exists(), r

        r = roundtrip({"id": "t-evil", "argv": ["rm", "-rf", "/"]})
        assert not r["ok"] and r["exit_code"] == 2, r

        # the tools of the earlier design are no longer allowlisted
        r = roundtrip({"id": "t-old", "argv": ["python3", "t3q.py", "health"]})
        assert not r["ok"] and r["exit_code"] == 2, r

        # our own reader, against a fixture database
        tools_dir = home / "t3-muse-tools"
        tools_dir.mkdir()
        repo_root = Path(__file__).resolve().parent.parent
        shutil.copy(repo_root / "tools" / "t3r.py", tools_dir / "t3r.py")
        fixture = t3_home / "userdata/statev2.sqlite"
        con = sqlite3.connect(fixture)
        con.execute("CREATE TABLE threads (id TEXT, title TEXT, status TEXT)")
        con.execute("INSERT INTO threads VALUES ('1', 'hello', 'active')")
        con.commit()
        con.close()

        req = {"argv": ["python3", "t3r.py", "health"]}
        r = roundtrip(dict(req, id="t-health"))
        assert r["ok"] and r["exit_code"] == 0, r
        health = json.loads(r["stdout"])
        assert health["table_count"] == 1 and health["exists"], health
        assert health["open_mode"] == "ro", health

        r = roundtrip(dict(req, id="t-schema",
                           argv=["python3", "t3r.py", "schema"]))
        assert r["ok"] and r["exit_code"] == 0, r
        schema = json.loads(r["stdout"])
        assert schema["tables"][0]["name"] == "threads", schema
        assert "title" in schema["tables"][0]["columns"], schema

        # status is allowlisted too; the fixture lacks projection tables,
        # so the reader itself reports that (exit 4) instead of running
        # something unintended
        r = roundtrip(dict(req, id="t-status",
                           argv=["python3", "t3r.py", "status"]))
        assert r["ok"] and r["exit_code"] == 4, r
        assert "projection_threads" in r["stdout"], r

        # our writer, against a fake t3 CLI
        shutil.copy(repo_root / "tools" / "t3w.py", tools_dir / "t3w.py")
        fake = t3_home / "bin/t3"
        fake.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys\n"
            "print(json.dumps({'argv': sys.argv[1:],"
            " 'threadId': 'tid-123'}))\n")
        fake.chmod(0o755)
        r = roundtrip(dict(id="t-wstart",
                           argv=["python3", "t3w.py", "start",
                                 "/some/project", "do the thing"]))
        assert r["ok"] and r["exit_code"] == 0, r
        started = json.loads(r["stdout"])
        assert started["threadId"] == "tid-123", started
        assert started["argv"][:2] == ["thread", "start"], started

        # writer validation: flag-like project, bad thread id, bad verb
        r = roundtrip(dict(id="t-wevil",
                           argv=["python3", "t3w.py", "start",
                                 "--evil", "x"]))
        assert not r["ok"] and r["exit_code"] == 2, r
        r = roundtrip(dict(id="t-wbadid",
                           argv=["python3", "t3w.py", "send",
                                 "not-a-thread-id", "hi"]))
        assert not r["ok"] and r["exit_code"] == 2, r
        r = roundtrip(dict(id="t-wbogus",
                           argv=["python3", "t3w.py", "bogus"]))
        assert not r["ok"] and r["exit_code"] == 2, r

        # show and send reach the CLI with bare and mcp: ids unchanged
        for n, tid in enumerate((UUID, f"mcp:{UUID}")):
            for argv in thread_id_commands(tid):
                r = roundtrip(dict(id=f"t-wid{n}-{argv[2]}", argv=argv))
                assert r["ok"] and r["exit_code"] == 0, r
                sent = json.loads(r["stdout"])["argv"]
                assert sent == ["thread", *argv[2:], "--json"], r

        # worktree start passes the flags through; unsafe values rejected
        r = roundtrip(dict(id="t-wworktree",
                           argv=["python3", "t3w.py", "start",
                                 "/some/project", "do the thing",
                                 "--worktree", "main",
                                 "--branch", "docs/rich-diagram"]))
        assert r["ok"] and r["exit_code"] == 0, r
        started = json.loads(r["stdout"])
        assert "--worktree" in started["argv"], started
        assert "docs/rich-diagram" in started["argv"], started
        r = roundtrip(dict(id="t-wwtbad",
                           argv=["python3", "t3w.py", "start",
                                 "/some/project", "do the thing",
                                 "--worktree", "--evil"]))
        assert not r["ok"] and r["exit_code"] == 2, r
        r = roundtrip(dict(id="t-wwtnoval",
                           argv=["python3", "t3w.py", "start",
                                 "/some/project", "do the thing",
                                 "--branch"]))
        assert not r["ok"] and r["exit_code"] == 2, r

        # project registration passes through; relative paths rejected
        r = roundtrip(dict(id="t-waddproj",
                           argv=["python3", "t3w.py", "add-project",
                                 "/some/project", "--title", "Demo"]))
        assert r["ok"] and r["exit_code"] == 0, r
        added = json.loads(r["stdout"])
        assert added["argv"][:2] == ["project", "add"], added
        r = roundtrip(dict(id="t-waddrel",
                           argv=["python3", "t3w.py", "add-project",
                                 "relative/path"]))
        assert not r["ok"] and r["exit_code"] == 2, r

        # the answer relay: validators reject before anything runs
        shutil.copy(repo_root / "tools" / "t3a.py", tools_dir / "t3a.py")
        sentinel = "BRIDGE-TEST-TOKEN-sentinel"
        fake_issue = fake
        env_seen = root / "env-seen"
        fake_issue.write_text(
            "#!/usr/bin/env python3\n"
            "import os\n"
            f"open({str(env_seen)!r}, 'w').write(os.environ.get('T3M_DB', ''))\n"
            f"print({sentinel!r})\n")
        fake_issue.chmod(0o755)
        request_id = ("runtime-request:provider:codex:provider-turn:"
                      "provider-turn%3Aabc:req_1")
        rejected = [
            ["answer", request_id, "approve"],
            ["answer", request_id, "deny"],
            ["answer", request_id, "--user-approved", "approve"],
            ["answer", "--user-approved", request_id, "approve"],
            ["answer", request_id, "plain text", "--user-approved"],
            ["answer", request_id, "approve", "--user-approved", "extra"],
            ["answer", request_id, "approve", "--force"],
            ["answer", request_id],
            ["answer"],
            ["answer", "-x", "hello"],
            ["answer", "bad id", "hello"],
            ["answer", "trailing-newline\n", "hello"],
            ["answer", request_id, ""],
            ["answer", request_id, "   "],
            ["answer", request_id, "-flag-like"],
            ["answer", request_id, "  -flag-like"],
            ["answer", request_id, "x" * 4001],
            ["answer", request_id, "nul\x00byte"],
            ["pending", "extra"],
            ["issue-token", "--ttl", "1d"],
            ["renew", "extra"],
            ["renew", "--ttl", "1d"],
            ["revoke-token"],
        ]
        for i, args in enumerate(rejected):
            r = roundtrip(dict(id=f"t-areject-{i}",
                               argv=["python3", "t3a.py", *args]))
            assert not r["ok"] and r["exit_code"] == 2, (args, r)
            assert "exit_code" in r and "stdout" not in r, (args, r)

        # allowed shapes reach the tool, which reports it has no token yet
        allowed = [
            ["pending"],
            ["renew"],
            ["answer", request_id, "approve", "--user-approved"],
            ["answer", request_id, "deny", "--user-approved"],
            ["answer", request_id, "use the blue one"],
            ["answer", request_id, "x" * 4000],
        ]
        for i, args in enumerate(allowed):
            r = roundtrip(dict(id=f"t-aallow-{i}",
                               argv=["python3", "t3a.py", *args]))
            assert r["ok"] and r["exit_code"] == 3, (args, r)
            assert json.loads(r["stderr"])["error"] == "NO_TOKEN", (args, r)

        # issue-token: the token reaches the file, never the mailbox
        r = roundtrip({"id": "t-aissue",
                       "argv": ["python3", "t3a.py", "issue-token"]})
        assert r["ok"] and r["exit_code"] == 0, r
        issued = json.loads(r["stdout"])
        token_file = Path(issued["token_path"])
        assert issued["issued"] is True, issued
        assert token_file.resolve().parent == tools_dir.resolve(), issued
        assert token_file.read_text().strip() == sentinel, issued
        assert token_file.stat().st_mode & 0o777 == 0o600, issued
        assert env_seen.read_text() == "", "T3M_DB must not reach t3a"
        mailbox_files = [*base.joinpath("outbox").iterdir(),
                         *base.joinpath("done").iterdir()]
        assert mailbox_files, "the mailbox should hold results"
        for path in mailbox_files:
            assert sentinel not in path.read_text(), path
        r = roundtrip({"id": "t-areissue",
                       "argv": ["python3", "t3a.py", "issue-token"]})
        assert r["ok"] and r["exit_code"] == 3, r
        assert json.loads(r["stderr"])["error"] == "TOKEN_EXISTS", r

        # t3a uses the runtime under the isolated home
        r = roundtrip({"id": "t-ahome",
                       "argv": ["python3", "t3a.py", "pending"]})
        assert r["ok"] and r["exit_code"] == 4, r
        failure = json.loads(r["stderr"])
        assert failure["error"] == "T3_NOT_RUNNING", r
        assert str(t3_home) in failure["message"], r
        current = "CURRENT-" + sentinel
        token_file.write_text(current)
        env_seen.unlink()
        renew = {"argv": ["python3", "t3a.py", "renew"]}
        r = roundtrip(dict(renew, id="t-arenew-noserver"))
        assert r["ok"] and r["exit_code"] == 4, r
        failure = json.loads(r["stderr"])
        assert failure["error"] == "T3_NOT_RUNNING", r
        assert str(t3_home) in failure["message"], r
        assert not env_seen.exists(), "the CLI must not have run"
        assert token_file.read_text() == current, r

        # with a server that does not answer the check, the CLI does run: the
        # token stays out of the mailbox and the token file keeps its content
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]
        probe.close()
        (t3_home / "userdata" / "server-runtime.json").write_text(
            json.dumps({"host": "127.0.0.1", "port": closed_port}))
        r = roundtrip(dict(renew, id="t-arenew-nocheck"))
        assert r["ok"] and r["exit_code"] == 4, r
        assert json.loads(r["stderr"])["error"] == "T3_NOT_RUNNING", r
        assert env_seen.read_text() == "", "T3M_DB must not reach t3a"
        assert token_file.read_text() == current, r
        assert token_file.stat().st_mode & 0o777 == 0o600, r
        temp_files = [p.name for p in tools_dir.iterdir()
                      if p.name.startswith(".t3a-token.")]
        assert temp_files == [], temp_files
        for path in [*base.joinpath("outbox").iterdir(),
                     *base.joinpath("done").iterdir()]:
            assert sentinel not in path.read_text(), path

        print("bridge smoke test: OK")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
