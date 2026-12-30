# Setup reference

This page is the reference for every setting, file, and command contract used
after setup. For the step-by-step path from an empty folder to a merged
practice ticket, follow [getting started](getting-started.md). Steps live in
that guide only; this page explains the details behind them.

## Prerequisites

- Python 3.11 or newer as `python3` on the `PATH` used by coo tools and their
  timers. Check with `python3 --version`. A lane command or timer that starts a
  login shell must also see 3.11 or newer there, for example
  `"${SHELL:-bash}" -lc 'python3 --version'`.
- `bash`, `git`, and the GitHub CLI (`gh`), signed in for the account or
  organisation that owns the product repositories. Run `gh auth setup-git`
  once if workers should clone and push over HTTPS with that login.
- The coo clone and one local clone per product repository under
  `site.repos_root`, each named exactly as in `repos.names`.
- An agent command approved for non-interactive runs. Export any credentials
  or settings it needs in the shell that starts coo or its timers. The
  reference launcher inherits the caller's environment and clears only
  inherited `COO_*` variables.

## Files and state

`tools/coo-init.py` writes `coo.toml`; `coo_config.py` reads it. A config path
can be set with `COO_CONFIG`; otherwise coo looks for `./coo.toml`, then
`~/.config/coo/coo.toml`. Keep the file private.

Unless overridden in `[site]`, runtime files live under `site.state_dir`:
`mailbox/`, `verdicts.jsonl`, `decisions-log.md`, `disabled` (the kill
switch), `launches.jsonl`, `logs/`, `pipeline-state-<repo>.json`,
`autofill-state-<repo>.json`, `<repo>/work/`, and `lane-workers/`.

A clone's local git identity is set with `git -C <clone> config user.name`
and `git -C <clone> config user.email` (keep it local to the clone, never
global). Author lanes refuse to start without it. If the product repository
has a `.github/allowed-authors.txt`, the email must match one pattern in that
file.

## Configuration keys

### `[site]`

| Key | Meaning |
| --- | --- |
| `org` | GitHub user or organisation that owns the repositories. |
| `repos_root` | Folder with one clone per repository in `repos.names`. |
| `state_dir` | Folder for coo runtime state. Default `~/.coo/state` in a generated config. |
| `mailbox_root` | Default `state_dir/mailbox`. |
| `verdicts_file` | Default `state_dir/verdicts.jsonl`. |
| `decisions_log` | Default `state_dir/decisions-log.md`. |
| `launches_file` | Optional launch ledger path. Default `state_dir/launches.jsonl`. See [launch ledger](launch-ledger.md). |
| `kill_switch` | Default `state_dir/disabled`. Creating this file makes the tools listed under [Can I stop it in a hurry?](faq.md#can-i-stop-it-in-a-hurry) stand down; dry runs and read-only commands still work. `coo-init`, `coo-check-post`, `coo-apply-guard` and `coo-lane-reference.sh` do not check it. |

### `[repos]`

| Key | Meaning |
| --- | --- |
| `names` | Repository names, each matching a clone folder under `repos_root`. |
| `check_command` | Shell command `coo-check-post.py` runs at the pull request head. Default `tools/coo-check.sh`. For Node use `npm test`; for Python use `python3 -m pytest` or the project's unittest command. A missing command stops with one clear error and posts no status. |
| `caps.default.*` | Limits used when a repository has no override section: `author_live`, `author_per_run`, `sensitive_live`, `spec_per_run`, `spec_live`, `rework_per_run`. A repository-specific table can override any value. |

### `[lanes]`

| Key | Meaning |
| --- | --- |
| `spawn_cmd` | Command that starts a worker: `<spawn_cmd> <lane> <repo> <tag> <prompt-file>`. The reference value is `tools/coo-lane-reference.sh spawn`. |
| `list_cmd` | Command that prints live worker titles, one per line, in the form `<lane> <repo> <tag>`. The reference value is `tools/coo-lane-reference.sh list`. |
| `author_lane`, `author_lane_big` | Author lane names for small and large tickets. |
| `reviewer_lane` | Lane used by `coo-review.py`. |
| `spec_lane` | Lane used by `coo-pipeline.py` to write a spec. |
| `seat_review_lanes` | Lanes whose passes may satisfy seat review rules. |
| `security_lanes` | Lanes whose passes satisfy the tier C security verdict. |
| `commands.<lane>` | Shell command string for one lane. `coo-init.py` fills the author, big author, reviewer, spec, and security lanes with the selected agent command. |

Every lane command runs in the worker worktree with `COO_PROMPT`, `COO_OUT`,
`COO_LANE`, `COO_REPO`, `COO_TAG`, and `COO_WORKTREE` set. Read the prompt from
`COO_PROMPT` and write the final output to stdout (captured into `COO_OUT`).
See [lanes](lanes.md) for custom runners and [the launch ledger](launch-ledger.md)
for the optional launch log.

### `[merge]`

| Key | Meaning |
| --- | --- |
| `method` | `squash`, `merge`, or `rebase`. `coo-ship.sh` refuses any other value. |
| `base_branch` | Branch pull requests must target. Default `main`. |
| `never_admin` | Documents the rule that ship never uses admin override; ship enforces it in every mode. |
| `seat_merge` | When true, a CEO seat may merge tier A and B pull requests through the gate checks. Tier C goes to the CTO for the stamp and merge. |

### `[security]`

| Key | Meaning |
| --- | --- |
| `trusted_associations` | GitHub author associations that may drive an agent, default `OWNER`, `MEMBER`, `COLLABORATOR`. |
| `trusted_label` | Label a maintainer can apply to an otherwise eligible ticket to mark it trusted. Default `coo-approved`. |

A ticket needs `ready-for-author` and a trusted author or the trusted label.
Untrusted issues never start a spec or author worker. Do not weaken these
rules to make a run pass.

### `[checks]`

| Key | Meaning |
| --- | --- |
| `required_fallback` | Required check names used only when branch protection cannot be read. Keep this equal to the required checks in branch protection so the doctor can confirm the match. |
| `advisory_suffix` | Checks whose names end with this suffix are ignored in fallback mode. |
| `fail_age_minutes` | Age limit for reporting a stale required check failure. |

### `[gates]`

`loosening_regex` lists path patterns considered gate-related for seat merges.
Seat merges refuse those paths and need the CTO countersign instead.

### `[tier]`
`[tier.repo_globs]` adds org-specific tier C path globs per repository for `coo-pipeline` spec proposals. The `coo-ship` merge gate currently uses built-in rules only. See [review tiers](review-tiers.md).

### `[tidy]`
Cleanup limits for `coo-reap.py`, `coo-clean.py`, and `coo-tidy.sh`: `worktree_dir`,
`worktree_min_idle_hours`, `max_worktrees_per_run`, `max_branches_per_run`, `stale_lane_minutes`,
`work_days`, `tmp_hours`, `max_deletions_per_run`, `log_max_mb`, `log_archives`,
`mailbox_archive_hours`, `disk_soft_gb`, `disk_hard_gb`, and `cto_seat`. See [tidy](tidy.md).

## Labels and branch protection

`tools/coo-labels.py --repo NAME --apply` creates these labels and the
configured trusted label: `backlog`, `needs-triage`, `ready-for-author`,
`lane-claimed`, `lane-failed`, `needs-spec`, `spec-proposed`, `held`,
`blocked`, `owner`, `security`, `tier-c`, plus `coo-approved` by default. The
doctor checks that every one is present.

Branch protection on the configured base branch must require at least one
status check and enforce the rule for admins. The required names must match
`[checks].required_fallback`; for the practice setup both are `coo-check`.
`coo-ci.py` reads the required names from branch protection and fails closed
when they are missing. Set the protection as shown in
[getting started](getting-started.md#6-protect-the-main-branch), or use the
repository settings page.

## Reference launcher

`tools/coo-lane-reference.sh` creates
`<repo>/.worktrees/<tag>-<lane>` on branch `<org>/<tag>`, based on
`origin/<org>/<tag>` when it exists or `origin/main` otherwise. It adds
`.worktrees/` once to the product clone's `.git/info/exclude`; it never changes
the product `.gitignore`.

A rework reuses an existing worktree only when it is on the requested branch,
clean, and not held by a live worker for the same repo and tag. It refuses
dirty or held worktrees, worktrees on another branch, and branches that exist
without a reusable worktree. It never deletes a worktree or pushes a branch.
The launcher does not write `launches.jsonl`; see
[the launch ledger](launch-ledger.md) to wire that optional ledger into a
custom launcher.

`git worktree remove` also drops gitignored files such as build output and
local environment files without warning, so clean them first. `coo-ship.sh`
removes clean merged worktrees and fast-forwards the product clone when it is
on the base branch and clean; a dirty clone gets a note and is left alone.

## Timers

Run timers as the local account that owns the clones and config. Set
`COO_CONFIG` in the timer environment or `cd` to the coo clone so `./coo.toml`
is found. Adjust intervals to suit the repo and agent budget. The two job
command lines used by the setup guide are installed by
[getting started](getting-started.md#7-schedule-the-two-loops); they run
`coo-autofill.py --repo <name>` and `coo-pipeline.py --repo <name>` from the
coo clone with `COO_CONFIG` set.

`coo-reap.py`, `coo-clean.py`, and `coo-tidy.sh` are dry-run by default. Add
`--apply` only after reviewing their output and local policy. The autofill and
pipeline loops may create workers or act on live GitHub state, so schedule
them only after configuration and trust rules are reviewed. The doctor
accepts cron lines, launchd plists in `~/Library/LaunchAgents`, or systemd
user services with enabled timer units in `~/.config/systemd/user`; see
[run by itself](how-to/run-by-itself.md) for the unit examples.

## Doctor

`tools/coo-doctor.py` checks Python, git, bash, gh, config, GitHub sign-in,
repository rights, clones and their base branches, local git name, labels,
branch protection and required check names, lane commands, timers, and free
disk. For each lane it checks the shell syntax and finds the program named
first. It does not run any lane program, keeping the doctor read-only. Starting
a lane and writing output is checked when the first ticket runs. Branch
protection must also enforce the rule for admins. Every check prints one line
starting with `OK` or `FAIL`; a `FAIL` line includes a `fix:` action. The doctor
only reads and never prints a token or an environment value. Pass `--config
PATH` to check a config outside the default search path. Run it again after
changing config, labels, protection, clones, or timers.

## Related reference

- [Getting started](getting-started.md), [How coo works](how-coo-works.md), [Lanes](lanes.md)
- [Review tiers](review-tiers.md), [The four-step loop](four-step.md), [Tidy](tidy.md), [Publishing checklist](publish-checklist.md)
