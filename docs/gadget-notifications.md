# Optional Gadget notifications

English | [日本語](gadget-notifications.ja.md)

The goal is to wake Muse within seconds of a T3 change. The Mac can check a
local SQLite snapshot cheaply. The expensive part today is waking Muse every
two minutes to find out whether anything happened.

## Routes

| Direction | Default | With the prototype |
| --- | --- | --- |
| Muse → T3 | Launch, send and read via T3 Connect MCP. The paired Mac's file mailbox provides local status, pending requests, answer relay and the existing fallback tools. | Unchanged. Only a human decides an answer or approval. |
| T3 → Muse | Muse's two-minute watcher reads the bridge and MCP. | The bridge detects a transition → SSH to a paired Linux host → `musegadget send-user-msg` → Muse checks the bridge and MCP immediately. The watcher still reconciles missed events. |

This prototype keeps the cron. A question may be visible only to MCP, a short
wait can fall between snapshots, and the gadget can be offline. Replacing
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

## Detecting a change

Watching `statev2.sqlite` alone misses commits in `statev2.sqlite-wal`.
Watching both files means handling coalesced events, checkpoints, replacements
and unrelated writes, then querying SQLite anyway. Instead, a daemon thread
in [notify.py](../bridge/notify.py) checks every five seconds after the previous
pass finishes. It closes the T3 connection before sending. Neither SSH nor
a locked database blocks mailbox processing.

- Read `~/.t3/userdata/statev2.sqlite` with `mode=ro` and `query_only`.
  One statement joins v2 threads, their highest-ordinal runs and pending
  runtime requests for **one configured project**. There is no 30-thread list
  limit. Ignore deleted and archived threads. As in `t3r`, include subagents
  only for pending requests.
- Pending `user_input` means `question`. Other pending kinds mean
  `approval-waiting`. Both can appear in one snapshot. Pending requests
  take precedence over `completed` and `failed`. Other run statuses,
  including an unexplained `waiting`, produce no guess.
- Silently seed existing events on the first good read per project, sender,
  host and session. The bridge keeps hashes in `notify.sqlite` beside its
  code. The dedupe key is **(thread ID, state, thread updated_at)** within
  that scope. New requests of the same kind in one revision share a wake-up.
  Also remember the run or request ID with the thread and state, so a title
  edit cannot resend a notice and a fast follow-up can finish between reads.
- A successful send is recorded before the next one. After an error, retry
  the current state in 30 seconds. Missing or incompatible v2 tables never
  trigger an immutable or legacy read. A timeout or crash after acceptance
  but before recording success can repeat a notice. There is no end-to-end
  delivery receipt. The history grows with observed runs and requests.
  Re-enabling an existing destination can surface changes made while off.

## Message boundary

`send-user-msg` appears as a **user message**. These are the only templates.

```text
[t3-muse] thread <id> completed.
[t3-muse] thread <id> failed.
[t3-muse] thread <id> question.
[t3-muse] thread <id> approval-waiting.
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

1. Install a bridge version that includes `notify.py`. The installer places
   the module without creating a config, starting a worker or installing the
   SDK. Use `t3_project_list` to find the project's ID.
2. For a dry run, put this JSON in `~/t3-muse-bridge/notify.json`, replacing
   the placeholder. Keep the file private. With `inbox/` empty, run
   `touch ~/t3-muse-bridge/restart-trigger/restart`. Check `bridge.log` for
   `notify: log enabled` and a single notice after a new test completion.
   No Linux host or credentials are needed.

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

5. Confirm `notify: ssh enabled`, then test a fresh thread. Verify the
   destination, measure time from the T3 change to Muse waking, and check that
   Muse verifies it before reporting once. Test a disconnected guest and
   recovery. SSH has a ten-second timeout. Check `bridge.log` for errors.
   To disable, remove `notify.json` and restart with an empty inbox.
   Uninstall without purge preserves configuration and history.

Automated tests use fixture databases, log output and mocked SSH. VM BLE
pairing, actual delivery, session routing and latency remain unverified.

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
