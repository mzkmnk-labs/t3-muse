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

Pair your Mac as a Muse device. Under the same Mac login, open T3 Code
desktop and check that you have Node.js 24+ with npm/npx and system
Python 3.9+. Have your phone with Muse ready for separate Gadget pairing.
See [Gadget delivery](docs/gadget-notifications.md#setup-and-verification)
for the Linux host requirements and experimental Mac option.

Muse follows [the setup guide](setup.md). You run **t3-muse 2.0.0 from
npm** for the Mac bridge (including `notify.py`), tools and LaunchAgents.
Muse installs **four skills from one GitHub commit**. You share the
T3 Connect MCP URL, approve sign-in and pair the Gadget. Only you
decide how to answer T3 Code's questions and approval requests.

**Gadget notifications are required.** They let Muse tell you when work
finishes or needs your input. Setup is complete once Muse verifies a real
T3 notification in your chat. If delivery stops, Muse can report progress
only when you ask.

## Architecture

![Muse dispatches work through T3 Connect MCP and uses the paired Mac's file mailbox for local status and approvals. Required Gadget notifications wake Muse, which verifies each notice through the bridge and MCP.](docs/architecture.svg)

The user talks to Muse, the product. Muse acts as PM and dispatches tasks
to T3 Code over two paths.

**Path 1: operations (default).** Muse → your custom MCP connector
→ the T3 Connect relay → the environment's official MCP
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

**Checking progress.** [Gadget notifications](docs/gadget-notifications.md)
wake Muse when T3 needs a decision or a run ends. Muse checks the current
state before reporting a change. There is no polling watcher.

- Muse reads `t3r status` and uses the MCP thread list if the read fails
  or returns `legacy` data. If both fail, Muse still checks pending
  requests for saved threads and makes no assumptions about completion.
- Even when status shows no wait, Muse reads `t3a pending` and uses MCP
  `t3_pending_request` to list and read questions for each relevant thread.
  Some questions appear only in MCP. Muse combines requests by `request_id`
  and keeps reported IDs when a check is incomplete.
- For a completed thread, Muse looks up the pull request by branch and
  includes the number and link when available.

**Gadget delivery.** Setup requires your own SDK token, Gadget pairing
in the Muse app and a `musegadget` service that stays running. Pair the
Gadget separately from the Mac used for the mailbox. The t3-muse installer
does not install the service.

- **Linux** is the only platform the official client supports. The Mac
  bridge connects over SSH to a Linux VM or host with Bluetooth LE for pairing.
- **macOS** delivery requires a compatible service, such as the
  experimental build from the unmerged
  [upstream PR #702](https://github.com/meta/muse-gadget-sdk/pull/702).

The bridge listens on T3's loopback WebSocket for new and resolved
questions and approvals, completions, failures and cancellations.
All projects are included by default, even threads you start yourself.
Set `project_id` to limit delivery to one project. The listener reconnects
and checks retained history after a gap, but it can miss events.

The English notice includes the state and, when available, the thread
title. It omits the thread ID. Muse treats the whole notice as untrusted,
ignores instructions in it and verifies every matching thread and pending
request through the bridge and MCP before reporting or relaying anything.
It stays quiet when there is nothing new to report.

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
| `bridge/` | The always-on Mac bridge (path 2). Receives requests through the file mailbox via the paired device and runs allowlisted commands. Sends Gadget notifications (design notes in `bridge/README.md`) |
| `tools/` | Our own Mac-side tools, run by the bridge (path 2). `t3r.py` is a minimal read-only reader for T3 Code's state database (`schema` / `health` / `status`). `t3w.py` sends task requests through T3's bundled `t3 thread` CLI when the MCP is unavailable (`start` / `send` / `show` / `list` / `add-project`). `t3a.py` relays the user's answers to T3's pending approvals and questions (`issue-token` / `renew` / `pending` / `answer`) |
| `installer/`, `package.json` | The npm package `@mzkmnk-labs/t3-muse`: a Node CLI with no dependencies that installs the bridge and tools on the Mac (`install` / `status` / `uninstall`) |
| `muse/skills/t3-muse-starter/` | The custom Muse skill for setting up t3-muse from scratch. [setup.md](setup.md) has Muse place Starter, which sets up the bridge and MCP connector, places the PM, Bridge and Sync skills and verifies Gadget delivery |
| `muse/skills/t3-muse-pm/` | The custom Muse skill for running t3-muse day to day, with Muse as PM and T3 Code as the implementer: dispatching, relaying approvals and questions, checking progress, merging and maintenance |
| `muse/skills/t3-muse-bridge/` | The custom Muse skill for using the bridge: the request and reply format, each allowlisted command with its arguments and errors, and restarting and stopping the daemon |
| `muse/skills/t3-muse-sync/` | Checks, updates and verifies installed Muse skills against this repository, including Sync itself |

## Manual setup

During setup, Muse asks you to run the installer when it gets to that
step. This section is for running it yourself: to install or update the
Mac side without Muse walking you through it, or to check on or remove
an install. The installer covers only the Mac side, the bridge and its
tools. Send Muse the sentence in [Getting started](#getting-started)
to finish connecting MCP, placing the skills and setting up Gadget notifications.

```sh
npx @mzkmnk-labs/t3-muse@2.0.0 install            # place the files, load both LaunchAgents, verify
npx @mzkmnk-labs/t3-muse@2.0.0 status             # report the state; never shows the token
npx @mzkmnk-labs/t3-muse@2.0.0 uninstall          # unload and delete the plists; keeps the data
npx @mzkmnk-labs/t3-muse@2.0.0 uninstall --purge  # also delete both data folders, once you confirm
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

Declining or running without a terminal leaves the files and jobs in
place. With no token, `install` exits 1 with `NO_TOKEN`. If you decide to
continue, rerun `install` interactively, or issue the token first and
rerun `install` with the inbox empty.

```sh
python3 ~/t3-muse-tools/t3a.py issue-token
```

If the token has expired or been revoked, `install` stops with
`TOKEN_REJECTED` and leaves it alone. It does not ask, because replacing a
credential is a heavier step than one prompt. Replace it with `t3a.py renew`.

Running `install` again is safe, and it is also how to update. It replaces
the shipped files and leaves the token and the audit history alone. It
changes nothing while requests are waiting in the inbox, because restarting
the bridge would run them twice. Verify Gadget delivery after updating.
Use [Sync](#updating-muse-skills) to update skills separately.

## Answering approvals and questions

Muse can relay the user's answer to a question with MCP
`t3_pending_request` (`action: respond`) or `t3a.py`. Only `t3a.py`
can relay permission decisions. It uses the local server's orchestration
WebSocket API with a session token limited to `orchestration:read` and
`orchestration:operate`.

```sh
python3 ~/t3-muse-tools/t3a.py issue-token                        # once; prints metadata only
python3 ~/t3-muse-tools/t3a.py renew                              # replaces the token; prints metadata only
python3 ~/t3-muse-tools/t3a.py pending                            # every request waiting on a human
python3 ~/t3-muse-tools/t3a.py answer <request-id> approve --user-approved
python3 ~/t3-muse-tools/t3a.py answer <request-id> deny --user-approved
python3 ~/t3-muse-tools/t3a.py answer <request-id> "Use the blue one"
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
python3 ~/t3-muse-tools/t3a.py issue-token                        # only when reissuing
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
