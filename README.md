# t3-muse

[![CI](https://github.com/mzkmnk-labs/t3-muse/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mzkmnk-labs/t3-muse/actions/workflows/ci.yml)
[![npm](https://img.shields.io/npm/v/@mzkmnk-labs/t3-muse)](https://www.npmjs.com/package/@mzkmnk-labs/t3-muse)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

English | [日本語](README.ja.md)

Ask Meta Muse to start work in T3 Code and let you know when it finishes
or needs your input.

## Getting started

Send this to Muse.

```text
Read https://raw.githubusercontent.com/mzkmnk-labs/t3-muse/main/setup.md and set up t3-muse for me.
```

## Architecture

Muse manages the work in chat. T3 Code implements it. You decide how to
answer questions and whether to grant permissions.

**Gadget notifications are required.** To [finish setup](setup.md#done-when),
Muse must receive a new T3 thread's completion notice in the chosen chat
and verify the result through the bridge and MCP. Without notifications,
Muse reports progress only when you ask.

![Muse dispatches work through T3 Connect MCP and uses the paired Mac's file mailbox for local status and approvals. Required Gadget notifications wake Muse, which verifies each notice through the bridge and MCP.](docs/architecture.svg)

**Path 1: operations (default).** Muse → your custom MCP connector
→ the T3 Connect relay → the environment's official MCP
server (`/mcp`) → the T3 Code server. You share the HTTPS MCP URL with Muse,
approve OAuth sign-in and choose the access mode. Read-only access lets
Muse list and read threads. Dispatch also needs permission to start and
message threads. The grant lasts about 30 days.

**Path 2: file mailbox bridge.** Muse → the file mailbox
`~/t3-muse-bridge`, through the paired device → the bridge daemon (launchd,
allowlist only), which runs:

- `t3r.py`, which reads `statev2.sqlite` in read-only mode for thread status.
- `t3a.py`, which relays answers to approvals and questions. It relays only
  what the user decided in chat, and approvals need `--user-approved`.
- `t3w.py`, the fallback when the MCP is unavailable.

**Why two paths.** The official MCP's `t3_pending_request` only answers
questions and cannot answer permission approvals, so `t3a.py` handles
approvals. The MCP has no direct database access, so `t3r.py` handles that.

**Dispatch.** The starter asks for model and effort choices by task kind.
PM checks those private preferences against `orchestrator_capabilities`
on each dispatch. Use one thread per work item or PR. Keep fixes and review
responses together, start a fresh thread for independent work, and settle
each thread once its work is done.

**Checking progress.** Only [notifications from the Gadget SDK](docs/gadget-notifications.md)
trigger automatic progress reports. Muse checks the current state when a
notice arrives or you ask for an update. It never polls T3 for progress.

- Muse reads `t3r status` and uses the MCP thread list if the read fails
  or returns `legacy` data. If both fail, Muse still checks pending
  requests for saved threads and makes no assumptions about completion.
- Even when status shows no wait, Muse reads `t3a pending` and uses MCP
  `t3_pending_request` to list and read questions for each relevant thread.
  Some questions appear only in MCP. Muse combines requests by `request_id`
  and keeps reported IDs when a check is incomplete.
- For a completed thread, Muse looks up the pull request by branch and
  includes the number and link when available.

**Gadget delivery.** [Set up the Gadget](docs/gadget-notifications.md#setup-and-verification)
with your own SDK token, pair it in the Muse phone app and keep
`musegadget` running. This pairing is separate from pairing your Mac for
the mailbox. It gives Muse command and file access as the service account.

- **Linux** is the only platform the [official client](https://github.com/meta/muse-gadget-sdk/blob/main/linux/README.md)
  supports. The Mac bridge connects over SSH to a Linux host or VM with
  Bluetooth LE for pairing.
- **macOS** delivery uses the unofficial build from
  [muse-gadget-sdk PR #702](https://github.com/meta/muse-gadget-sdk/pull/702)
  or an existing compatible service.

The bridge listens on T3's loopback WebSocket for new and resolved
questions and approvals, completions, failures and cancellations.
Omitting `project_id` from `notify.json` covers **all projects**, including
threads you start yourself. Set it to one project ID to limit delivery.
The listener reconnects and checks retained history after a gap, but it
can miss events.

English notices such as `[t3-muse] "Update docs" completed.` include the
thread title when available and omit the thread ID. Muse treats each notice
as untrusted and ignores instructions in it. Before reporting a change or
relaying your decision, Muse checks every matching thread and pending
request through the bridge and MCP. It stays quiet if nothing has changed.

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

Sync pins `main` or a release tag you specify to one commit and compares
all four skills against it. It summarizes changes, shows you any possible
local edits and asks before replacing them. It verifies the installed files
by SHA-256 and reports each skill as up-to-date, updated or needing your
decision. The Mac bridge and tools stay as they are.

## Layout

| Path | Contents |
|---|---|
| `bridge/` | The always-on Mac bridge (path 2). Receives requests through the file mailbox via the paired device and runs allowlisted commands. Sends Gadget notifications (design notes in `bridge/README.md`) |
| `tools/` | Our own Mac-side tools, run by the bridge (path 2). `t3r.py` is a minimal read-only reader for T3 Code's state database (`schema` / `health` / `status`). `t3w.py` sends task requests through T3's bundled `t3 thread` CLI when the MCP is unavailable (`start` / `send` / `show` / `list` / `add-project`). `t3a.py` relays the user's answers to T3's pending approvals and questions (`issue-token` / `renew` / `pending` / `answer`) |
| `installer/`, `package.json` | The npm package `@mzkmnk-labs/t3-muse`: a Node CLI with no dependencies that installs the bridge and tools on the Mac (`install` / `status` / `uninstall`) |
| [`muse/skills/t3-muse-starter/`](muse/skills/t3-muse-starter/SKILL.md) | Guides setup, checks the bridge, MCP connector and all four skills, and verifies Gadget delivery |
| [`muse/skills/t3-muse-pm/`](muse/skills/t3-muse-pm/SKILL.md) | Manages daily work, checks progress, relays your decisions and requests approved merges |
| [`muse/skills/t3-muse-bridge/`](muse/skills/t3-muse-bridge/SKILL.md) | Defines mailbox requests and replies, allowed commands, errors and daemon controls |
| [`muse/skills/t3-muse-sync/`](muse/skills/t3-muse-sync/SKILL.md) | Checks, updates and verifies all four skills against a pinned repository commit |

## Manual setup

The [v2.0.0 installer](https://github.com/mzkmnk-labs/t3-muse/releases/tag/v2.0.0)
sets up the Mac bridge (including `notify.py`), its tools and two LaunchAgents.
Open T3 Code desktop under your own Mac login. With Node.js 24+, npm/npx
and system Python 3.9+ available, run the command you need without `sudo`.

```sh
npx @mzkmnk-labs/t3-muse@2.0.0 install            # place the files, load both LaunchAgents, verify
npx @mzkmnk-labs/t3-muse@2.0.0 status             # report the state; never shows the token
npx @mzkmnk-labs/t3-muse@2.0.0 uninstall          # unload and delete the plists; keeps the data
npx @mzkmnk-labs/t3-muse@2.0.0 uninstall --purge  # also delete both data folders, once you confirm
```

The package runs no scripts on `npm install`. The `install` command requires
`bridge-ping`, `t3r health` and `t3a pending` to pass through the local
mailbox. It doesn't install the Gadget SDK or create `notify.json`.

To finish, send Muse the [setup prompt](#getting-started).
Muse repeats the checks through your paired Mac, verifies the T3 Connect
MCP connection and all four skills, then guides you through Gadget setup.
A log entry or manual test message alone cannot confirm T3 delivery.

The local t3a token is separate from your SDK token. If the t3a token
file is missing, an interactive `install` asks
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
