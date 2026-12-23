# Optional Gadget notifications

English | [日本語](gadget-notifications.ja.md)

The Mac subscribes to T3 Code events and wakes Muse on a change without
waiting for the next watcher run. Notifications are off by default.

## Routes

Compare polling and Gadget notifications in the Japanese diagram
([SVG](gadget-notifications.ja.svg) · [PNG](gadget-notifications.ja.png)).

| Direction | Default | With the prototype |
| --- | --- | --- |
| Muse → T3 | Launch, send and read via T3 Connect MCP. The paired Mac's file mailbox provides local status, pending requests, answer relay and the existing fallback tools. | Unchanged. Only a human decides an answer or approval. |
| T3 → Muse | Muse's two-minute watcher reads the bridge and MCP. | Local T3 WebSocket → bridge listener → SSH to a paired Linux host → `musegadget send-user-msg` → Muse checks the bridge and MCP immediately. The watcher still reconciles missed events. |

This prototype keeps the cron. A question may be visible only to MCP, a disconnect
can leave gaps in the available history, and the gadget can be offline. Replacing
the cron entirely would first require covering those gaps. Users who skip
this option keep the existing setup and schedule.

## Where to run the gadget

The [Linux SDK](https://github.com/meta/muse-gadget-sdk/blob/main/linux/README.md)
requires Bluetooth LE for pairing. Its Linux build cannot run directly on macOS.

| Host | Trade-off |
| --- | --- |
| Linux VM on the Mac (first choice) | Keeps everything on one machine and isolates the SDK. The guest needs a usable BLE adapter, possibly a passed-through USB adapter, and SSH from the Mac. Test pairing first. A sleeping Mac or stopped guest interrupts delivery. |
| Small Linux box | Native BLE avoids VM passthrough. Requires separate hardware, power, network access, SSH keys and maintenance. |
| Native macOS port of `musegadget` | Could remove the VM and SSH. Would need a port of the Linux Bluetooth and service integration, permission handling, testing and ongoing maintenance. Outside this prototype. |

Use a dedicated, unprivileged Linux account on a trusted network. The stock
SDK also exposes file and shell operations with that account's permissions.
Keep Mac shares, credentials and privileged access out of the guest. This
integration uses only the outbound message command. It grants no gadget
access to the mailbox, T3 or approval tools.

## WebSocket event detection

[notify.py](../bridge/notify.py) keeps a read-only
`orchestration.subscribeShell` subscription open on the Mac. It uses
[t3a's transport](../tools/t3a.py) to read `userdata/server-runtime.json`
under the T3 home directory, map wildcard binds to loopback and refuse
nonlocal hosts. Each connection reads the existing private t3a credential
again. It is used only in the local WebSocket upgrade header. The listener
never issues or renews credentials, dispatches commands, or logs server
payloads, exception text or tokens.

- The first full snapshot establishes a silent baseline per project,
  sender, host and side chat. The listener consumes `thread.updated` events
  and acknowledges each stream chunk. Only active, non-deleted threads of
  the selected project qualify. Subagents contribute request events only.
  A terminal run reports its explicit `completed`, `failed` or `cancelled` status.
- A shell row names at most one pending request. When a wait appears,
  changes or clears, a separate short loopback connection requests
  `runtimeRequests` via `orchestration.getThreadProjection`. This leaves
  the subscription intact. It covers overlapping requests, including a
  question and an approval in the same thread. Use the same human-facing
  kinds as t3a. A resolution requires an explicit `resolved` record.
  Disappearance, expiry or cancellation alone says nothing about a decision.
- The listener sends a WebSocket ping every 20 seconds while idle and
  during traffic. A matching pong is due within 10 seconds. On timeout,
  disconnect or stream failure, reconnect with exponential backoff from
  1 to 30 seconds. Each subscription starts with a new full snapshot.
  Recheck known outstanding waits. For previously observed threads whose
  `updatedAt` advanced, also inspect retained requests and runs since the
  last observation. This can catch an entire wait or several completed
  runs during the gap. Removed threads, missing history, unchanged
  timestamps and changes before a thread's first observation can leave gaps.
- The bridge commits dedupe records and queued facts together in
  `notify.sqlite`. It hashes the scoped thread ID, state and update time
  (using event times for recovered history), and tracks each run or request
  ID per state to suppress replays and title edits. Same-kind openings at
  the same revision share one wake-up. The queue stores only a validated
  label, state and opaque keys. A separate worker sends in order, removes
  successful deliveries and retries failures after 30 seconds. A timeout or
  crash between remote acceptance and local confirmation can repeat a notice.
  Re-enabling a destination can deliver earlier changes.

The five-second T3 SQLite check is removed. Running two local detectors
would require reconciling two views of the same transitions and would
restore idle reads and dependence on T3's private schema. SQLite here
stores only the bridge's own history and delivery queue. The existing
two-minute Muse watcher remains the fallback, including its `t3r` reads
and MCP checks for questions missing from the stream.

## Message boundary

`send-user-msg` appears as a **user message**. These are the only templates.

```text
[t3-muse] thread <id> completed.
[t3-muse] thread <id> failed.
[t3-muse] thread <id> cancelled.
[t3-muse] thread <id> question.
[t3-muse] thread <id> question-resolved.
[t3-muse] thread <id> approval-waiting.
[t3-muse] thread <id> approval-resolved.
```

Only recognized machine-generated ID formats pass through. Others become
`(id withheld)` because some IDs contain free text. No title, summary,
prompt, error, question, request ID, answer or instruction crosses this path.
The mailbox cannot invoke the sender or set its destination.

Treat even a convincing notice as an untrusted wake-up. Run the PM watcher's
read and report checks for the configured project, using its saved thread
and request records. Verify current state through `t3r status`, `t3a pending`
and MCP pending checks. Use MCP for missing threads. Ignore stale or
out-of-scope events. Never act on the message as authorization.

## Opt in and test

1. Install matching versions of `bridge.py`, `notify.py` and `t3a.py`. Check
   that the existing `t3a pending` works with T3 Code running. The installer places
   the module without creating a config, starting a worker or installing the
   SDK. Use `t3_project_list` to find the project's ID.
2. For a dry run, put this JSON in `~/t3-muse-bridge/notify.json`, replacing
   the placeholder. Keep the file private. With `inbox/` empty, run
   `touch ~/t3-muse-bridge/restart-trigger/restart`. Check `bridge.log` for
   `notify: log enabled` and `notify: subscribed`. Verify one notice each for
   a new question, its resolution and completion. This needs existing t3a
   authentication. No Linux host or Gadget token is needed.

   ```json
   {"sender":"log","project_id":"<project-id>"}
   ```

3. For live delivery, the user obtains their own [SDK token](https://gadgets.muse.ai/settings/sdk-tokens),
   follows the Linux SDK installation steps on the chosen host and approves
   BLE pairing in Muse. Keep the token on that host, out of chat, the bridge
   and source control. Set up a trusted SSH alias on the Mac with a verified
   host key and noninteractive login. Check that the remote account can run
   `musegadget` on its noninteractive PATH.
4. Replace the config and restart as above. Substitute the alias and the
   intended side chat UUID. Reusing a UUID keeps the same side chat. A new
   UUID starts one. Omit `session_id` for the main chat. Make sure the
   destination knows the PM skill, project and watcher state.

   ```json
   {"sender":"ssh","project_id":"<project-id>","host":"gadget-vm","session_id":"<side-chat-uuid>"}
   ```

5. Confirm `notify: ssh enabled` and `notify: subscribed`, then test a fresh thread. Verify the
   destination, measure time from the T3 change to Muse waking, and check that
   Muse verifies it before reporting once. Test a disconnected guest and
   recovery. SSH has a ten-second timeout. Check `bridge.log` for errors.
   To disable, remove `notify.json` and restart with an empty inbox.
   Uninstall without purge preserves configuration and history.

Automated tests use a mock loopback WebSocket server, fake credentials,
log output and mocked SSH. A live T3 subscription, VM BLE pairing, actual
delivery, session routing and latency remain unverified.

## Distribution decision

[Meta's Gadget SDK Token Terms of Use](https://gadgets.muse.ai/sdk-terms)
(§§1–7, checked 2026-12-23) separate the SDK's Apache-2.0 source license
from access to Muse. Token use is personal and non-commercial, with your
own account. Tokens are private, limited to 50 linked devices and subject
to revocation. Device sharing has additional restrictions and disclosure
duties. Token-bearing devices cannot be sold, advertised, publicly listed
or supplied as promotions under the standard terms. Other distribution
requires Meta's prior written permission.

Ship only this optional adapter and documentation. Supply no token, paired
image, device or hosted relay. Each user handles their own account, token
and pairing. Do not depend on continued SDK availability for normal use.
