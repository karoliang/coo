# Setup

This guide wires coo to local product clones and an agent runner you approve.
The reference lane script starts workers locally. The coo loops that inspect
GitHub need the GitHub CLI authenticated for the repositories you configure.
The steps use bash-compatible commands and work on macOS and Linux.

## Prerequisites

- Python 3.11 or newer as `python3` on the `PATH` used to run coo and its
  timers. Check with `python3 --version`. If a lane command or timer starts a
  login shell, confirm that shell sees 3.11 or newer too, for example
  `"${SHELL:-bash}" -lc 'python3 --version'`.
- `bash`, `git`, and the GitHub CLI (`gh`).
- GitHub CLI authentication for the org or user that owns the product repos.
  Run `gh auth setup-git` once (or use `gh repo clone` or SSH keys) so
  `git clone` and workers can reach the repositories with that login.
- A clone of this coo repository and one local clone per product repository.
- An approved non-interactive agent runner that accepts a prompt file, with
  any credentials or environment it needs exported in the shell that runs
  coo. The reference launcher inherits the caller's environment and clears
  only inherited `COO_*` variables.

## Configure coo

1. Copy `coo.example.toml` to `coo.toml` and keep the local file private. A
   ticket needs both `ready-for-author` and the configured trusted label from
   `[security].trusted_label` (default `coo-approved`). Apply them with
   `gh issue edit <N> --repo <ORG>/<REPO> --add-label ready-for-author --add-label <trusted_label>`.
2. Set `site.org`, `site.repos_root`, `site.state_dir`, and `repos.names`.
   `repos_root` contains one clone named exactly for each repo in `repos.names`.
   In each product clone, set a local `user.name` and an allowed `user.email`
   with `git -C <clone> config user.name "Your Name"` and
   `git -C <clone> config user.email "noreply@users.noreply.github.com"`.
   Keep this identity local to the clone, never set it globally.
   Unless explicitly set, runtime paths live under `site.state_dir`: `mailbox/`,
   `verdicts.jsonl`, `decisions-log.md`, `disabled` (the kill switch),
   `launches.jsonl`, `logs/`, `pipeline-state-<repo>.json`,
   `autofill-state-<repo>.json`, `<repo>/work/`, and `lane-workers/`.
   `site.mailbox_root`, `site.verdicts_file`, `site.decisions_log`, and
   `site.kill_switch` can each override their default.
3. Set `COO_CONFIG` to the config path, for example
   `export COO_CONFIG="$PWD/coo.toml"`.
4. Review the trust label and associations in `[security]`, the base branch,
   and required check fallback names. Do not weaken them to make a run pass.
   Set optional `repos.check_command` to the product test command that
   `coo-check-post.py` should run in the detached PR-head worktree. It defaults
   to `tools/coo-check.sh`. For Node, use `check_command = "npm test"`; for
   Python, use `check_command = "python3 -m pytest"`. A missing command stops
   with one clear error and posts no status. `[checks].required_fallback` is
   used only when coo cannot read branch protection. The example lists
   `build` and `test`, so replace them with your repository's required check
   names (for the example gate below, `coo-check`).
5. Preview the standard labels with
   `python3 tools/coo-labels.py --repo product-a`. Review the printed commands,
   then apply them with `python3 tools/coo-labels.py --repo product-a --apply`.
   Applying labels also creates the configured `[security].trusted_label` (or
   `coo-approved` when unset).
6. Enable branch protection for the base branch. Require the `coo-check`
   status, prevent force pushes, and enforce the rule for admins. For example,
   run this from the coo clone after replacing `ORG` and `REPO`:

   ```bash
   gh api -X PUT repos/ORG/REPO/branches/main/protection --input - <<'JSON'
   {"required_status_checks":{"strict":true,"contexts":["coo-check"]},"enforce_admins":true,"required_pull_request_reviews":null,"restrictions":null,"allow_force_pushes":false}
   JSON
   ```

   If coo cannot read branch protection, set `coo-check` in
   `[checks].required_fallback` so the fallback matches this required status.
7. In `[lanes]`, keep the reference `spawn_cmd` and `list_cmd` values, then
   uncomment `[lanes.commands]` and replace each example with your runner.
   Each lane command is a shell command string. It runs in the worker
   worktree and receives `COO_PROMPT`, `COO_OUT`, `COO_LANE`, `COO_REPO`,
   `COO_TAG`, and `COO_WORKTREE`. The reference launcher clears inherited
   `COO_*` variables and passes every other environment variable through, so
   export any runner credentials, `PATH` entries, or settings in the shell
   that starts coo (or its timer). Test the command once before wiring it in.
   Read the prompt from `COO_PROMPT`; write final output to stdout, which coo
   captures in `COO_OUT`.
8. Check config and tools locally with `tools/coo-check.sh`.

For maintainers, see the [release checklist](publish-checklist.md).

The reference launcher creates `<repo>/.worktrees/<tag>-<lane>` on
`<org>/<tag>`, based on `origin/<org>/<tag>` when it exists or `origin/main`
otherwise. It adds `.worktrees/` once to the product clone's
`.git/info/exclude`; it never changes the product `.gitignore`. A rework reuses
an existing worktree only when it is on the
requested branch, clean, and not held by a live worker for the same repo and
tag. It refuses dirty or held worktrees, worktrees on another branch, and
branches that exist without a reusable worktree. It never deletes a worktree
or pushes a branch. The reference launcher does not write `launches.jsonl`;
see [the launch ledger](launch-ledger.md) to wire that optional ledger into a
custom launcher.

`git worktree remove` also drops gitignored files such as build output and
local environment files without warning, so clean them first.

## Timers

Run timers as the local account that owns the clones and config. Set
`COO_CONFIG` in the timer environment. Adjust intervals to suit the repo and
agent budget. Start with dry runs and cleaners without `--apply`.

Example crontab entries, from the coo clone directory:

```cron
*/10 * * * * cd /path/to/coo && python3 tools/coo-autofill.py --repo product-a
*/5 * * * * cd /path/to/coo && python3 tools/coo-pipeline.py --repo product-a
*/15 * * * * cd /path/to/coo && python3 tools/coo-reap.py
25 * * * * cd /path/to/coo && python3 tools/coo-clean.py all
35 * * * * cd /path/to/coo && bash tools/coo-tidy.sh
```

`coo-reap.py`, `coo-clean.py`, and `coo-tidy.sh` are dry-run by default.
Add `--apply` only after reviewing their output and local policy. The first
two loops may create workers or act on live GitHub state, so schedule them
only after configuration and trust rules are reviewed.

## Run one live loop

1. A trusted repository member creates a ticket with a complete `task_class`,
   `tier`, `allowed_files`, `check`, and `expect` spec. A maintainer can also
   apply the configured trusted label to an otherwise eligible ticket.
2. Run `python3 tools/coo-autofill.py --repo product-a`. It selects a trusted
   `ready-for-author` ticket and starts the configured author lane. GitHub
   label indexing can lag a few seconds; if autofill reports no ready issues
   right after you add the labels, rerun it. A zero exit from the launcher
   means the worker process started, not that it finished. Its stdout and
   stderr go to `<state_dir>/<repo>/work/<tag>-<lane>.out`; if no PR appears,
   read that file and run `tools/coo-lane-reference.sh list` to see whether
   the worker is still live. An empty output file and no live worker usually
   mean the lane command failed immediately, often because its environment
   was missing in the shell that started autofill.
3. The author works in its child worktree, runs the ticket check, pushes its
   branch, and opens a PR. Wait for the worker to exit (check
   `tools/coo-lane-reference.sh list`), then find the PR with
   `gh pr list --repo ORG/REPO`. After it opens, run
   `python3 tools/coo-check-post.py REPO <PR>` to run the local gate at the PR
   head and set the `coo-check` status. The lane wrapper should leave its
   final response in stdout so it is captured in the matching state output
   file.
4. Wait until the required checks are green: the `coo-check` status from
   step 3 and any CI checks your repository requires. Run
   `tools/coo-review.py REPO <PR>` to create the exact-head review worktree,
   run the configured reviewer lane command, and record its independent
   verdict using `docs/REVIEW.md`.
5. Once all required checks and the required review verdict pass, run
   `tools/coo-ship.sh REPO PR HEAD40 "note"` with the full 40-character head
   SHA. Get it with
   `gh pr view PR --repo ORG/REPO --json headRefOid -q .headRefOid`.
   `coo-ship` verifies the gates and merges without admin override. After
   a successful merge it removes clean worktrees under the configured
   `tidy.worktree_dir` in the product clone at `site.repos_root/<REPO>`, even
   when ship runs from another directory. It fetches `origin` there and
   fast-forwards the configured base branch when that clone is clean and on
   the base branch. A dirty clone or one on another branch gets one `note:`
   line and ship still succeeds. The PR closes the ticket.

   Keep strict branch protection enabled. If a PR is behind main, `coo-ship`
   says so, merges main into the PR branch, pushes the update, and runs
   `coo-check` at the new head. It records the earlier review carry with both
   heads only when main left the PR's own files unchanged; otherwise it runs a
   new review. Conflicts stop with instructions, and ship makes at most three
   update rounds. It never force pushes.

For tier C, include the independent security verdict too. For setup and
runtime details, see [lanes](lanes.md), [review tiers](review-tiers.md), and
[the four-step workflow](four-step.md).
