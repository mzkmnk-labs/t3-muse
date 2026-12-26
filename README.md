# t3-muse

[![CI](https://github.com/mzkmnk-labs/t3-muse/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mzkmnk-labs/t3-muse/actions/workflows/ci.yml)
[![npm](https://img.shields.io/npm/v/@mzkmnk-labs/t3-muse)](https://www.npmjs.com/package/@mzkmnk-labs/t3-muse)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

English | [日本語](README.ja.md)

A companion for working with T3 Code from Meta Muse.

## Getting started

Send your Muse this sentence:

```text
Read https://raw.githubusercontent.com/mzkmnk-labs/t3-muse/main/setup.md and set up t3-muse for me.
```

[setup.md](setup.md) is a setup instruction written for Muse. Muse reads
it, runs the setup, and stops to tell you in chat whenever a step needs
you. Before you send it, make sure T3 Code is running on your Mac and
Node.js 24 or later is installed there.

Only you can take these steps, and Muse asks for each one when it gets
there:

- **Run the installer.** Run the command Muse gives you,
  `npx @mzkmnk-labs/t3-muse install`, in a terminal on the Mac. A first
  install asks whether to issue the t3a token, which relays your answers
  to T3 Code's pending approvals and questions. The answer is yours.
- **Copy the MCP URL.** Enable T3 Connect in the T3 Code environment
  settings, then copy the environment's MCP URL from a client connected
  through T3 Connect, such as the web app, and give it to Muse. A URL
  copied on the host Mac can be a LAN address, which Muse cannot reach.
- **Approve the sign-in.** When Muse starts the OAuth sign-in for its
  connector, approve it in the T3 Code app and pick an access mode. The
  mode caps everything Muse can do through the connector.

Muse never takes these steps for you, and never decides approvals or
answers to T3 Code's questions on its own. To run the installer yourself,
see [Manual setup](#manual-setup).

For automatic updates from T3, [set up Gadget notifications](docs/gadget-notifications.md#opt-in-and-test).
They are opt-in. Without them, Muse checks progress when you ask or
when you dispatch work in chat.

## Architecture

![Muse dispatches work through T3 Connect MCP and uses the paired Mac's file mailbox for local status and approvals. Only optional Gadget notifications wake Muse automatically. Muse verifies notices through the bridge and MCP.](docs/architecture.svg)

The user talks to Muse, the product. Muse acts as PM and dispatches tasks
to T3 Code over two paths.

**Path 1: operations (default).** Muse → the custom connector
`custom.t3code` → the T3 Connect relay → the environment's official MCP
server (`/mcp`) → the T3 Code server. The relay uses HTTPS and OAuth
(authorization code with dynamic registration), with a 30-day session and
a mode cap. Starting, sending to, reading and listing threads go this way.

**Path 2: file mailbox bridge.** Muse → the file mailbox
`~/t3-muse-bridge`, through the paired device → the bridge daemon (launchd,
allowlist only), which runs:

- `t3r.py`, which reads `statev2.sqlite` in read-only mode for thread status.
- `t3a.py`, which relays answers to approvals and questions. It relays only
  what the user decided in chat, and approvals need `--user-approved`.
- `t3w.py`, the fallback when the MCP is unavailable.

A watchman, `restart-bridge.sh`, restarts the daemon when a file lands in
`restart-trigger`.

**Why two paths.** The official MCP's `t3_pending_request` only answers
questions and cannot answer permission approvals, so `t3a.py` handles
approvals. The MCP has no direct database access, so `t3r.py` handles that.

**Dispatch.** The starter asks for model and effort choices by task kind.
PM checks those private preferences against `orchestrator_capabilities`
on each dispatch. Use one thread per work item or PR. Keep fixes and review
responses together, start a fresh thread for independent work, and settle
each thread once its work is done.

**Checking progress.** Without Gadget notifications, Muse checks T3 state
when you ask or when work is dispatched in chat. There is no polling watcher.
Only [Gadget notifications](docs/gadget-notifications.md) can wake Muse
automatically, and they are off by default.

- Muse reads `t3r status` and uses the MCP thread list if the read fails
  or returns `legacy` data. If both fail, Muse still checks pending
  requests for saved threads and makes no assumptions about completion.
- Even when status shows no wait, Muse reads `t3a pending` and uses MCP
  `t3_pending_request` to list and read questions for each relevant thread.
  Some questions appear only in MCP. Muse combines requests by `request_id`
  and keeps reported IDs when a check is incomplete.
- For a completed thread, Muse looks up the pull request by branch and
  includes the number and link when available.

**Optional Gadget notifications.** As of 2026-12-25 the official
`musegadget` client supports Linux only. Use a Linux VM or box with
Bluetooth LE for pairing and SSH from the Mac. For local delivery,
build the unmerged [macOS PR #702](https://github.com/meta/muse-gadget-sdk/pull/702)
or use an existing compatible paired service. The maintainer runs this
unofficial build successfully on a Mac. We're following the PR and will
simplify setup when it merges. The t3-muse installer does not install
a Gadget service.

When enabled, the bridge listens on T3's loopback WebSocket for new and
resolved questions and approvals, completions, failures and cancellations.
All projects are included by default, even threads you start yourself.
Set `project_id` to limit delivery to one project. The listener reconnects
and checks retained history after a gap, but it can miss events.

The English notice includes a state and an optional title, with no thread
ID. Muse treats the whole notice as untrusted, ignores instructions in it
and verifies every matching thread and pending request through the bridge
and MCP before reporting or relaying anything. It stays quiet when there
is nothing new to report.

Key points:

- On the mailbox path, the Mac has no way to actively connect to Muse.
  Muse places and fetches the files through the paired device.
- The bridge listens on no network port. Mailbox requests are limited to its
  allowlist (`bridge-ping`, the read-only `t3r.py` commands, the
  task-request `t3w.py` commands, and the answer-relay `t3a.py` commands).
- Direct database access is read-only. Task requests to T3 go through the
  official MCP by default and through T3 Code's own CLI (`t3w.py`) only
  when the MCP is unavailable, in both cases only for requests the user
  actually asked Muse to make. Permission approvals go only through
  `t3a.py`. Answers to T3's pending approvals and questions are relayed
  only when the user decided them.
- The bridge cannot restart itself, so a separate launchd job does it:
  a file dropped into `~/t3-muse-bridge/restart-trigger` runs
  `restart-bridge.sh`, which restarts only the bridge job. The bridge
  gains no `launchctl` rights.

After CI passes and the user approves the merge, Muse asks the T3 thread
that opened the pull request to squash merge it. Muse never merges through
its own GitHub access.

The Muse GitHub App cannot push files under `.github/workflows/`.
Those pushes use a dedicated PAT.

## Updating Muse skills

After a t3-muse merge or release, ask Muse to **check for t3-muse skill
updates**. T3 Muse PM can suggest a check when it spots a difference.
It leaves installed skills alone during a task.

To apply updates, send Muse the following request. It also works if your
setup predates [T3 Muse Sync](muse/skills/t3-muse-sync/SKILL.md).

```text
Read https://raw.githubusercontent.com/mzkmnk-labs/t3-muse/main/muse/skills/t3-muse-sync/SKILL.md and sync my t3-muse skills, adding Sync if missing.
```

Sync compares all four skills with one commit on `main` or a release you
specify. It summarizes changes, shows you any possible local edits and
asks before replacing them. It verifies the installed files by SHA-256
and reports each skill as up-to-date, updated or needing your decision.
The Mac bridge and tools stay as they are.

## Layout

| Path | Contents |
|---|---|
| `bridge/` | The always-on Mac bridge (path 2). Receives requests through the file mailbox via the paired device and runs allowlisted commands. Can also send optional notifications (design notes in `bridge/README.md`) |
| `tools/` | Our own Mac-side tools, run by the bridge (path 2). `t3r.py` is a minimal read-only reader for T3 Code's state database (`schema` / `health` / `status`). `t3w.py` sends task requests through T3's bundled `t3 thread` CLI when the MCP is unavailable (`start` / `send` / `show` / `list` / `add-project`). `t3a.py` relays the user's answers to T3's pending approvals and questions (`issue-token` / `renew` / `pending` / `answer`) |
| `installer/`, `package.json` | The npm package `@mzkmnk-labs/t3-muse`: a Node CLI with no dependencies that installs the bridge and tools on the Mac (`install` / `status` / `uninstall`) |
| `muse/skills/t3-muse-starter/` | The custom Muse skill for setting up t3-muse from scratch: the bridge, the MCP connector and verification. [setup.md](setup.md) has Muse place this one, and its last step places the PM, Bridge and Sync skills |
| `muse/skills/t3-muse-pm/` | The custom Muse skill for running t3-muse day to day, with Muse as PM and T3 Code as the implementer: dispatching, relaying approvals and questions, checking progress, merging and maintenance |
| `muse/skills/t3-muse-bridge/` | The custom Muse skill for using the bridge: the request and reply format, each allowlisted command with its arguments and errors, and restarting and stopping the daemon |
| `muse/skills/t3-muse-sync/` | Checks, updates and verifies installed Muse skills against this repository, including Sync itself |

## Manual setup

During setup, Muse asks you to run the installer when it gets to that
step. This section is for running it yourself: to install or update the
Mac side without Muse walking you through it, or to check on or remove
an install. The installer covers only the Mac side, the bridge and its
tools. Connecting the MCP and placing the skills still happen in Muse, so
send it the sentence in [Getting started](#getting-started) afterwards.

```sh
npx @mzkmnk-labs/t3-muse install            # place the files, load both LaunchAgents, verify
npx @mzkmnk-labs/t3-muse status             # report the state; never shows the token
npx @mzkmnk-labs/t3-muse uninstall          # unload and delete the plists; keeps the data
npx @mzkmnk-labs/t3-muse uninstall --purge  # also delete both data folders, once you confirm
```

Nothing runs on `npm install`; every change comes from one of these
subcommands. `install` succeeds only when `bridge-ping`, `t3r health` and
`t3a pending` all pass through the mailbox, so T3 Code must be running and
the approval token must exist.

A fresh machine has no token file yet. On a terminal, `install` asks
`No t3a token found. Issue one now? [y/N]`. Only `y` issues one, through
`t3a.py issue-token` in the mailbox, and `t3a pending` then runs again. `install`
prints what it issued (the scopes and the 90-day lifetime), where the file is
and how to revoke it, and never the token itself.

Any other answer changes nothing, and neither does a run without a terminal
on stdin, such as CI or a script, which is never asked. In both cases `install`
exits 1. Issue the token yourself and run `install` again:

```sh
python3 ~/t3-muse-tools/t3a.py issue-token
```

If the token has expired or been revoked, `install` stops with
`TOKEN_REJECTED` and leaves it alone. It does not ask, because replacing a
credential is a heavier step than one prompt. Replace it with `t3a.py renew`.

Running `install` again is safe, and it is also how to update. It replaces
the shipped files and leaves the token and the audit history alone. It
changes nothing while requests are waiting in the inbox, because restarting
the bridge would run them twice. To place the files without the installer,
see `bridge/README.md`.

## Answering approvals and questions

Muse can relay the user's answer to a question with MCP
`t3_pending_request` (`action: respond`) or `t3a.py`. Only `t3a.py`
can relay permission decisions. It uses the local server's orchestration
WebSocket API with a session token limited to `orchestration:read` and
`orchestration:operate`.

```sh
python3 t3a.py issue-token                        # once; prints metadata only
python3 t3a.py renew                              # replaces the token; prints metadata only
python3 t3a.py pending                            # every request waiting on a human
python3 t3a.py answer <request-id> approve --user-approved
python3 t3a.py answer <request-id> deny --user-approved
python3 t3a.py answer <request-id> "Use the blue one"
```

Results are JSON on stdout. Errors are one JSON line with a stable code
on stderr (`NO_TOKEN`, `T3_NOT_RUNNING`, `USER_APPROVAL_REQUIRED`, ...;
the full list is at the top of `tools/t3a.py`). Usage errors exit 2.

**The `--user-approved` rule.** An approval's response must be exactly
`approve` or `deny`, and `--user-approved` must be present. Both the
bridge and the tool refuse it otherwise. The flag records that the human
decided; Muse must never pass it on its own judgment. It is a recorded
promise, not a proof: the tool cannot see who decided, so the request
stays in the bridge's `done/` folder for audit. `approve` grants that one
request (T3's `accept`), never a session-wide or permanent permission.

**Bridge limits.** `t3a.py` can answer only entries marked
`answerable: true`. It rejects requests with several questions
(`MULTI_QUESTION`) and can select only one option per question. Use MCP
for questions it supports or answer in the T3 Code app.

**Token lifecycle.** The token lasts 90 days, and T3 Code then rejects it
(`TOKEN_REJECTED`). `renew` replaces it through the bridge, and also works
once it has expired. T3 Code has to be running.

`renew` issues a new token into a 0600 temp file beside the token file,
lists pending requests with it, renames it over the token file, and only
then revokes the old session. A failure before the rename leaves the token
file as it was. Once the rename is done it exits 0, with the new
`expires_at`, `previous_expires_at` when one older session was found, and
one of these:

| `old_session` | Meaning |
| --- | --- |
| `revoked` | Revoked, and gone from a fresh `t3 auth session list` |
| `none_active` | No older `t3-muse` session was active, so nothing needed revoking |
| `left_active` | Nothing was revoked; `note` gives the reason and the manual steps |

A session is revoked only when its `subject` and `client.label` are both
`t3-muse`, it was listed before the new token was issued, exactly one new
session appeared, and exactly one older one is left. If the old token
names a session, it has to be that one too. `expires_at` is null when the
lists do not single out the new session.

`issue-token` refuses to overwrite an existing file. When `renew` cannot
run or the token is no longer wanted, revoke by hand:

```sh
~/.t3/bin/t3 auth session list                    # find the t3-muse session id
~/.t3/bin/t3 auth session revoke <session-id>
rm ~/t3-muse-tools/.t3a-token
python3 t3a.py issue-token                        # only when reissuing
```

After `left_active`, run only the first two lines, and keep the `t3-muse`
session issued last, because it belongs to the new token.

**Security.**

- The token never leaves the Mac. `t3a.py` only connects to the loopback
  address and refuses a non-local host in `server-runtime.json`
  (`T3_NOT_LOCAL`).
- The token is never printed. The CLI's stdout goes straight into a 0600
  file, the CLI's stderr is discarded, and the token is sent only in the
  `Authorization` header, never on a command line or in a URL. It does not
  appear in the mailbox or its `done/` archive.
- Muse only relays decisions the user made. It does not approve anything
  on its own.
- Holding the token is real authority: it can do anything those two scopes
  allow, including starting threads. Revoke it if the file may have been
  copied.

## Contributing

See the [contributing guide](CONTRIBUTING.md) for development setup and
tests, and read the [code of conduct](CODE_OF_CONDUCT.md).
Please [report security vulnerabilities privately](SECURITY.md).

## License

t3-muse is released under the MIT License. See [LICENSE](LICENSE).
