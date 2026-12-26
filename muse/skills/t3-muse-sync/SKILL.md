# T3 Muse Sync

Use this skill when the user asks to check, sync or update t3-muse skills, after a t3-muse merge or release, or when another skill spots version drift. Unless the user requests a sync or update, just compare and report.

T3 Muse Starter handles first setup. T3 Muse PM can suggest a sync between tasks. The npm package supplies Mac files. Its version does not identify the GitHub skills commit. Work only in the user's Muse custom skills folder. Leave the Mac bridge, tools, credentials and other skills alone.

## Choose one repository revision

- The source of truth is `muse/skills/` in https://github.com/mzkmnk-labs/t3-muse. During setup, keep Starter's pinned main commit. Otherwise resolve the requested release tag or, by default, the latest `main` to one full commit ID. Use that same commit throughout, even if the branch moves.
- In a checkout, fetch from the repository above and read committed files directly. This example gets the PM instructions on `main` from the checkout root.

  ```sh
  git fetch https://github.com/mzkmnk-labs/t3-muse.git main &&
    rev=$(git rev-parse 'FETCH_HEAD^{commit}') &&
    git show "$rev:muse/skills/t3-muse-pm/SKILL.md"
  ```

  Without a checkout, resolve the commit on GitHub and fetch the raw files at `https://raw.githubusercontent.com/mzkmnk-labs/t3-muse/<commit>/muse/skills/<skill>/<file>`. If a target file cannot be fetched, stop and report it. Never install a working tree edit, a PR preview or an error page.
- Locate the actual custom skills folder from the user's setup. Match the same directory names on both sides. Check `t3-muse-starter`, `t3-muse-pm`, `t3-muse-bridge` and `t3-muse-sync`. Each installs `SKILL.md` and `skill.yaml`. Include `SKILL.ja.md` if installed and shipped. Leave unrelated files in place. Never follow symlinks or replace a whole directory.

## Compare before writing

For each file, compute SHA-256 over the exact installed and target bytes, including final newlines. For example, use `shasum -a 256` on each file. For a mismatch, look up that skill's last verified commit in the setup or sync report and fetch the same path at that commit for the **old** hash. Never assume the previous commit on `main` was installed.

| Comparison | Action |
|---|---|
| Installed matches target | Leave the file alone. |
| Installed matches old and differs from target | Summarize the change from old to target. A sync request covers this update. |
| Installed differs from both old and target | Protect the local edit. Show the diff and ask before replacing it. |
| Installed differs from target and the old version is unknown | Treat it as a possible local edit and ask the same question. |

Summarize the proposed changes per skill in chat before writing. For local edits, show old vs. installed and old vs. target, or installed vs. target if the old version is unavailable. Redact secrets. Ask whether to keep the local copy or replace it with the repository version. Leave the entire skill untouched pending the user's answer. A general sync request does not authorize discarding edits.

If a skill or required file is missing, add it only if requested. This also covers older installations without Sync. For a check only, go straight to the report and mark proposed changes as **needs user decision**.

When an update changes how Muse checks progress, explain the impact in the summary. Gadget notifications are required. If delivery is unavailable, Muse can report progress only when asked. There is no polling watcher. If setup is incomplete, point the user to T3 Muse Starter. Sync leaves notification settings and project records untouched.

## Update and verify

Apply these steps to one approved skill at a time, starting with Sync itself.

1. Recheck that the installed files still match the comparison. If anything changed, compare again before writing. Copy only the approved files, byte for byte, from the pinned commit.
2. Read every file in scope for this skill back from its destination and recompute SHA-256. Require every hash to match the target. On failure, name the file, report any partial update and leave the last verified commit unchanged. Record the target commit for each fully verified skill in the report so the next sync has a baseline.
3. If you replaced or added Sync, **re-read the newly installed `t3-muse-sync/SKILL.md` before continuing**. Follow the new instructions with the same target and user decisions. If Sync fails verification or cannot be re-read, stop.

## Report

Give the target commit once and one line per skill. Use one of these statuses.

- **up-to-date** — all hashes already matched.
- **updated** — all hashes now match. Include a short summary of what changed.
- **needs user decision** — name the outstanding difference or verification failure and the next choice. Say if the user chose to keep a local edit.
