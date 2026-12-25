# Contributing to t3-muse

Bug reports, documentation fixes and code changes are welcome. For a bug or
feature idea, [open an issue](https://github.com/mzkmnk-labs/t3-muse/issues/new/choose).
For a suspected vulnerability, follow the [private reporting instructions](SECURITY.md).
Please follow our [code of conduct](CODE_OF_CONDUCT.md).

## Set up a checkout

You'll need Git, Node.js 24 or later with npm, and Python 3.9 or later.
Use macOS for the live bridge. The tests also run on Linux. They use fixtures
and stubs, so you can run them without installing the bridge or issuing a token.
There are no npm or Python dependencies to install.

Fork the repository, then replace `YOUR-USERNAME` with your GitHub username.

```sh
git clone https://github.com/YOUR-USERNAME/t3-muse.git
cd t3-muse
git switch -c my-change
```

## Make the change

- Write original code. Do not port or closely copy another companion
  implementation, even if its license permits it.
- Keep approvals in human hands. Preserve the bridge allowlist and explain
  any proposed change to what the bridge can run.
- Keep English and Japanese documentation pairs in sync, including the
  architecture diagrams. If behavior changes, update the relevant
  [Muse skills](muse/skills/) in the same PR.
- Keep personal paths, identifiers and secrets out of commits, logs and
  screenshots. Leave `__HOME__` in the plist templates.

## Test and submit

From the repository root, run the test suites. On macOS, use the system
Python to match CI.

```sh
(
  set -e
  if [ "$(uname)" = Darwin ]; then export PATH="/usr/bin:$PATH"; fi
  for test in bridge/test_*.py tools/test_*.py .claude/hooks/test_*.py installer/test_*.py; do
    python3 "$test"
  done
)
```

See the [CI workflow](.github/workflows/ci.yml) for the full set of checks,
including syntax checks and the advisory [skill audit](.claude/hooks/README.md).
If you add a test file, give it its own `run: python3 <file>` step in CI.

Open a pull request against `main`. Explain why the change helps, how you
verified it and what you couldn't test.
