# Troubleshooting

Every message a coo tool can print when it stops, what it means, and what to do. Find your line, fix the cause, and run the same command again. Text after a colon in the output often comes from `git`, `gh` or your shell; read it as the clue to the cause. New to a word? See [words explained](words.md).

## Start, config and setup

- `coo: no config found. Copy coo.example.toml to coo.toml or set COO_CONFIG.`: no `coo.toml` was found. Copy the example, edit it, or set `COO_CONFIG` to its path.
- `coo needs Python 3.11 or newer; found <major>.<minor>`, `coo-init needs Python 3.11 or newer; found <major>.<minor>`, `coo demo needs Python 3.11 or newer; found <version>.`: the running Python is too old. Install Python 3.11 or newer and make `python3` point to it.
- `coo-check: Python 3.11 or newer is required; python3 not found`, `coo-check: Python 3.11 or newer is required; found <version>`: same fix; `python3` is missing or too old on `PATH`.
- `Install Python 3.11 or newer and make sure python3 --version shows it, then run this command again.`: printed with the demo message above. Fix `python3`, then rerun.
- `<who>: STANDING DOWN, kill switch present (<path>)`, `coo-labels: STANDING DOWN, kill switch present`, `STANDING DOWN: kill switch present`: the kill switch file exists. Delete it to resume, or keep it to stay stopped. See [stop and pause](how-to/stop-and-pause.md).
- `coo-init: refusing to overwrite existing <path>`: the output file already exists. Choose another `--output` or move the old file.
- `coo-init: output folder does not exist: <path>`: create the folder or point `--output` at an existing one.
- `coo-init: cannot write <path>: <error>`: the folder is not writable. Fix permissions or pick another folder.
- `coo-init: missing answer for <label>; pass its command-line option`: input ended before the question was answered. Pass that question as an option, for example `--org`.
- `coo-init: <label>: <reason>`: one answer was rejected. The reason names the fix: `use a GitHub org or user name with letters, digits and single hyphens`, `folder does not exist: <path>`, `give at least one repository name`, `bad repository name: <name>`, `repository names must not repeat`, `give the command that runs the project tests`, `shell quoting problem: <error>`, `command file not found: <first>`, `command not found on PATH: <first>`, `give a branch name such as main`, `git is not installed or not on PATH`, `not a valid git branch name: <value>`, `choose claude, codex or other`, `<agent> was not found on PATH; install it or choose other`, `use a whole number from 1 to 50`.
- `coo-init: clone missing (clone the repository there first): <paths>`: the named repositories are not cloned under the folder. Clone them there, then run init again.

## Doctor

`FAIL <name>: <detail>; fix: <fix>`: one setup check failed. The line already contains the fix; do it and run `python3 tools/coo-doctor.py` again. The check names are:

- `FAIL python` with `found <version>, need 3.11 or newer`: Python is too old. Install 3.11 or newer.
- `FAIL git`, `FAIL bash`, `FAIL gh` with `not found or did not start`: install the program and put it on `PATH`.
- `FAIL config` with `cannot read coo.toml (<error>)`, `coo: no config found...`, `coo needs Python...` or `site.org, site.repos_root, repos.names or merge.base_branch is missing or empty`: fix `coo.toml` or run `python3 tools/coo-init.py`.
- `FAIL github sign-in` with `not signed in or gh auth status failed`: `gh` is not signed in. Run `gh auth login`.
- `FAIL rights <owner/repo>`: `cannot read repository settings` or `permission <level> cannot push or merge`. Check the name and login, or ask an owner for write access.
- `FAIL clone <repo>`: `no git clone at <path>`, `folder is not a git working tree`, `no origin remote` or `base branch <branch> not found`. Clone or repair the repository clone under `site.repos_root`.
- `FAIL git name <repo>`: `user.name or user.email is missing`. Set both in that clone's local git config.
- `FAIL labels <owner/repo>`: `missing <count> label(s): <names>`, `cannot list labels` or `could not read label list`. Run `python3 tools/coo-labels.py --repo <repo> --apply`.
- `FAIL branch protection <owner/repo>`: `cannot read protection for <branch>`, `<branch> has no required status checks`, `<branch> does not enforce the rule for admins`, or `required checks <names> do not match [checks].required_fallback`. Fix branch protection as in [getting started](getting-started.md), or set `required_fallback` to the names GitHub reports.
- `FAIL lane <lane>`: `command is not set`, `command is empty`, `shell syntax error`, `no program found in command` or `program not found: <program>`. Fix `[lanes.commands].<lane>` in `coo.toml`.
- `FAIL timers`: `missing timer for <loops>`. Add the timer lines from [getting started](getting-started.md), or use launchd or systemd as in [run by itself](how-to/run-by-itself.md).
- `FAIL disk`: `cannot read free disk space` or `<n> GB free, need at least 1 GB`. Free disk space, then run doctor again.

The final doctor line is `doctor: <n> OK, <m> need repair` and the exit code is 1 while any check fails.

`coo-check: FAILED` and `FAIL <step>`: a local gate step failed; the full output of the step follows the line. Fix that step's finding. `coo-check: all good` means every step passed.

- `run  unit tests`: the unit tests are running quietly; this usually takes one to two minutes and output appears only if the step fails. Seeing this line after `parse tools/tier.py` means the check is still working, not stopped.
- `coo-check: stopped during <step>`: the check was interrupted while running that step, by Ctrl-C, a closed terminal or a tool timeout. Run the same command again and give it one to two minutes for the unit tests.

## Check posting (`coo-check-post.py`)

- `coo-check-post: usage: coo-check-post.py REPO PR_OR_SHA`: pass exactly two arguments: a repository name and a PR number or 40-character SHA.
- `coo-check-post: PR_OR_SHA must be a 40-character lowercase SHA or a positive PR number`: the second argument is neither. Use the full head SHA or the PR number.
- `coo-check-post: could not resolve PR <n>: <error>`: `gh` could not read the PR. Check the number, the repository name and `gh auth status`.
- `coo-check-post: gh returned invalid head SHA for PR <n>`: GitHub gave an unexpected answer. Check `gh auth status` and run again.
- `coo-check-post: gh is not installed or not on PATH`: install GitHub CLI and put `gh` on `PATH`.
- `coo-check-post: product clone not found: <path>`: clone the repository under `site.repos_root`, or fix the name.
- `coo-check-post: could not fetch origin in <path>: <error>`, `coo-check-post: could not fetch head <sha> from origin: <error>`: fix network, login or remote access in that clone, then rerun.
- `coo-check-post: could not prepare product git exclude or worktree directory: <error>`: the clone's `.git` area is not writable. Fix permissions or disk space.
- `coo-check-post: could not create detached worktree at <sha>: <error>`: git could not check out that commit. Fetch it and check that the clone is healthy.
- `coo-check-post: check command '<command>' from repos.check_command is missing`: the test command path does not exist in the repository or on `PATH`. Fix `repos.check_command` in `coo.toml`.
- `coo-check-post: could not run gate: <error>`: the check command could not start. Run that command by hand in the repository to see why.
- `coo-check-post: could not post coo-check status: <error>`: the check ran but GitHub refused the status. Check `gh auth status` and rights on the repository.
- `coo-check-post: gate status posted, but could not remove temporary worktree: <error>`: remove the leftover folder under `.worktrees/` by hand once it is idle.
- `coo-check-post: coo-check failed on <sha7>`: the repository gate failed. Read the output above the line, fix the failure, commit and push; then run `coo-check-post.py` again.

## Review (`coo-review.py`)

- `usage: coo-review.py REPO PR (PR must be a positive number)`: pass a repository name and a positive PR number, optionally followed by `--kind review|security` (default `review`) and `--lane LANE`.
- `coo-review: --kind must be review or security`: pass `--kind review` or `--kind security`; the second read uses `security`.
- `coo-review: reviewer lane command is not configured`, `coo-review: security lane command is not configured`: set `lanes.reviewer_lane` or `lanes.security_lanes` and its `[lanes.commands]` entry.
- `coo-review: no security lane configured (lanes.security_lanes is empty)`: configure `lanes.security_lanes` before running a security second read.
- `coo-review: security lane '<lane>' is not allowed by lanes.security_lanes`: pass a `--lane` listed in `lanes.security_lanes`, or omit `--lane` to use the first configured security lane.
- `coo-review: linked ticket spec is missing (<reason>); refusing to record security verdict`: the linked ticket has no valid spec block. Fix the ticket's fenced spec and run the security read again.
- `coo-review: linked ticket has no check command; refusing to record security verdict`: the ticket spec has no `check` command. Add one to the ticket.
- `coo-review: ticket check failed (<rc>): <output>; refusing to record security verdict`: the ticket's `check` command failed in the clean review worktree. Fix the failure, push the new head and run the security read again.
- `coo-review: could not read PR information from gh`, `coo-review: could not read linked ticket body through gh REST`: check the PR number, repository name, `gh auth status` and network.
- `coo-review: PR is missing a valid headRefOid or headRefName`: the PR has no readable head. Push a branch and open the PR again.
- `coo-review: PR title or body must link a ticket with Closes/Fixes/Resolves #N`: add a line such as `Closes #12` to the PR body or title.
- `coo-review: author ledger is missing (<path>); refusing review`: no verdict ledger exists yet. Let the loop record the author session first, as in getting started step 10.
- `coo-review: no author session recorded for <branch>; refusing review`: the branch has no recorded author. Record it with `coo-verdict.py author` (autofill and pipeline do it at launch) and run review again.
- `coo-review: generated reviewer session matches a recorded author session; refusing self-review`: the same session would review its own work. Use a different reviewer session or command.
- `coo-review: review folder is dirty or not a clean registered worktree; refusing to alter it: <path>`: a leftover `.worktrees/pr<N>-review` folder is dirty or unknown. Inspect it, then remove it by hand if it holds nothing you need.
- `coo-review: could not remove clean review worktree: <error>`: git could not remove the old review folder. Close programs using it, then rerun.
- `coo-review: could not prepare product git exclude; refusing worktree creation: <error>`, `coo-review: could not create clean review worktree: <error>`: the clone could not create the review worktree. Check permissions, disk space and git health.
- `coo-review: could not fetch PR head: <error>`: `gh` or git could not fetch the PR branch. Check login and network.
- `coo-review: fetched worktree HEAD does not match PR headRefOid`: the PR moved while review was starting. Run review again on the new head.
- `coo-review: reviewer lane command failed (<rc>): <output>`: the reviewer program stopped with an error. Read its output and fix the command or the input.
- `coo-review: reviewer output has no verdict for exact head <sha>; nothing recorded`: the reviewer did not end with a valid `VERDICT: ... <sha>` line. Fix the reviewer prompt or output format and run again.
- `coo-review: could not record verdict: <error>`: the verdict could not be written to the ledger. Fix the error shown and run again.
- `coo-review: recorded <VERDICT> verdict`: the verdict was recorded and is not a pass (for example `FAIL` or `INCONCLUSIVE`). Fix the findings, push a new commit, and review the new head. See [fix a failed review](how-to/fix-failed-review-or-check.md).
- `coo-review: <error>`: another config or file error was caught. Fix what the message names.

## Verdicts (`coo-verdict.py`)

- `refused: kind must be review or security`: pass `--kind review` or `--kind security`.
- `refused: --reviewer and --author session ids are required`: pass both session ids when recording a verdict.
- `refused: self-review refused: reviewer equals author`: use a reviewer session different from the author.
- `refused: no verdict line for this exact head in the output file`: the output file has no `VERDICT: ... <head>` for this head. Rerun the review for this head.
- `refused: --ref and --session are required`: pass both when recording an author session.
- `refused: carry heads must be 40-character lowercase SHAs`: pass full commit ids for `--from-head` and `--to-head`.
- `refused: no valid source PASS <kind> verdict/output at <head>`: there is no valid passing verdict to carry from that head. Run a new review instead.
- `no: no author recorded for <branch>: cannot verify reviewer independence`: record the author session first, then check again.
- `no: no security lane configured (lanes.security_lanes is empty)`: set `lanes.security_lanes` for tier C work.
- `no: a FAIL <kind> verdict exists at <sha8>`: a failing verdict blocks this head. Fix the findings and push a new commit.
- `no: no valid PASS <kind> verdict at <sha8> from a reviewer other than the author`: no passing independent verdict exists at this exact head. Run `coo-review.py` on this head; for tier C run the security second read with `--kind security`.
- `no: tier C needs two different reviewer sessions at <sha8>; the same reviewer cannot supply both review and security verdicts`: tier C requires two different reviewer sessions at the exact head. Run the security second read with a different reviewer session.

## Ticket files (`coo-allowed-files.py` and `spec.py`)

- `allowed-files: OUTSIDE <paths>`: the PR changes files not listed in the ticket's `allowed_files`. Move the change back inside the list, or update the ticket first.
- `allowed-files: no linked ticket`: the PR body or title does not say `Closes #N`, `Fixes #N` or `Resolves #N`. Add the link.
- `allowed-files: ticket #<n> was not written or approved by a trusted author`: ask a repository owner, member or collaborator to write or approve the ticket, or add the trust label.
- `allowed-files: ticket #<n> has no valid spec (<reason>)`: fix the fenced block in the ticket. Reasons: `no fenced block with task_class`, `missing field <name>`, `bad tier`, `empty allowed_files`, `more than <n> files without split`, `paths not on main: <paths>`.
- `allowed-files: file list truncated (<n> of <m>): cannot verify`: GitHub returned only part of the changed file list. Retry; if it repeats, make the PR smaller.
- `coo-allowed-files: gh command failed`: `gh` could not read the PR or ticket. Check login, network and the PR number.

## Merge (`coo-ship.sh`)

- `bad repo name`, `bad PR number`, `head must be 40 lowercase hex`, `bad merge.method <method>`: wrong arguments or config. Pass the repository name, PR number and full lowercase head SHA; set `merge.method` to `squash`, `merge` or `rebase`.
- `cannot read kill_switch from config; failing closed`, `cannot read product clone root`: `coo.toml` is missing a needed setting or cannot be read. Fix config and check with `coo-doctor.py`.
- `STANDING DOWN: kill switch present`: the kill switch file exists. Remove it to merge.
- `cannot read PR`, `cannot read PR merge state`: `gh` could not read the PR. Check login, network and the PR number.
- `HEAD MOVED: now <sha>`, `HEAD MOVED: fetched PR head is <sha>`: the PR changed after you captured the head. Capture the current head and rerun.
- `REFUSED: PR base is <base>, configured base is <configured>`, `REFUSED: head repo '<repo>' is not <owner>/<repo> (fork or deleted)`: open the PR against the configured base branch from the same repository, not a fork.
- `STOPPED: PR #<n> conflicts with main; merge main into <branch>, resolve conflicts, push, and rerun coo-ship`: do what it says: merge the base branch into the PR branch, resolve, commit and push, then ship the new head.
- `PR #<n> is still behind main after 3 update rounds; not merged`: coo updated the PR three times and it is still behind. Merge the base branch into the PR branch by hand, push, and ship the new head.
- `STOPPED: product clone not found at <path>`: clone the repository under `site.repos_root`.
- `STOPPED: could not read changed files for PR #<n>`, `STOPPED: could not fetch main and PR #<n>`, `STOPPED: could not resolve PR #<n> head`: git or `gh` could not read the PR in the product clone. Fix login, network or clone health and rerun.
- `STOPPED: could not create update worktree for PR #<n>`, `STOPPED: could not remove temporary update worktree for PR #<n>`, `STOPPED: could not resolve updated head for PR #<n>`, `STOPPED: could not compare PR #<n> files with main`: a local git step failed while updating the PR branch. Fix the clone or permissions shown by git and rerun.
- `STOPPED: push of updated PR #<n> branch was rejected; no merge attempted`: git could not push the updated branch. Check branch protection and rights; merge the base branch by hand if needed.
- `STOPPED: coo-check failed at updated PR #<n> head <new>`: after updating the branch the repository gate failed. Fix the gate at that head.
- `STOPPED: could not carry <kind> verdict to updated PR #<n> head <new>`: the old verdict could not be carried to the new head. Run a new review at the new head.
- `STOPPED: new review failed at PR #<n> head <new>`: the new review did not pass. See [fix a failed review](how-to/fix-failed-review-or-check.md).
- `STOPPED: new security verdict needed at PR #<n> head <new>`: tier C needs a security verdict at the new head. Run the security lane and record it.
- `REFUSED: no ticket spec to verify the diff against`: the PR has no linked ticket with a valid spec. Add `Closes #N` and a valid spec to the ticket.
- `REFUSED: files outside the ticket's allowed_files`, `REFUSED: allowed_files check failed (rc <n>)`: the diff leaves `allowed_files` or cannot be checked. Fix the ticket or the diff. A maintainer can pass `COO_ALLOW_EXTRA=1` with a note starting `ALLOW_EXTRA:` only for the outside-files refusal.
- `REFUSED: required CI is not green`: a required check failed, is pending, or did not run. Read `ci: not green: <names>` above it and fix that check.
- `REFUSED: tier C needs lanes.security_lanes set in config (no security lane configured)`: configure `lanes.security_lanes` before shipping tier C work.
- `REFUSED (seat): merge.seat_merge is off in config`, `REFUSED (seat): tier <tier> is CTO-stamped; file for-stamp`, `REFUSED (seat): gate-related paths need the CTO countersign: <paths>`: a seat merge may cover only tier A or B when `merge.seat_merge` is on and no gate-loosening path is touched. Send the change to the CTO.
- `REFUSED: verdict gate failed for tier <tier>`: no valid independent verdict exists at this exact head (tier C also needs a security verdict from a different reviewer session at the same head). Read the `no:` line above, then run review on this head.
- `merge failed: <output>`: GitHub refused the merge (for example branch protection or a moved head). Read the output and fix the cause.

`ci: not green: <names>`, `no checks reported`, `<name> (missing)`, `coo-ci: could not read checks`, `coo-ci: gh command failed`: the required-check check failed. Wait for checks to finish, fix failing ones, or check `gh` login and network.

## Worker lanes (`coo-lane-reference.sh`)

- `usage: <script> spawn <lane> <repo> <tag> <prompt-file> | list`: wrong arguments. Use `spawn` with four values or `list` alone.
- `coo-lane-reference: lane, repo, and tag must use letters, digits, dot, underscore, or hyphen, and cannot be . or ..`, `coo-lane-reference: prompt file is missing or unreadable: <path>`: fix the tag or prompt path.
- `coo-lane-reference: site.org unavailable`, `coo-lane-reference: site.repos_root unavailable`, `coo-lane-reference: site.state_dir unavailable`, `coo-lane-reference: lane command unavailable: <lane>`, `coo-lane-reference: invalid or missing lane configuration`: config is incomplete for this lane. Run doctor and fix `coo.toml`.
- `coo-lane-reference: configured agent command is unavailable: <program>`: the agent program is not on `PATH`. Install it or fix the lane command.
- `coo-lane-reference: repository clone missing: <path>`: clone the repository under `site.repos_root`.
- `coo-lane-reference: author spawn requires a local allowed git identity; type git -C "<path>" config user.name "Your Name" and git -C "<path>" config user.email "noreply@users.noreply.github.com".`: set both in that clone's local config.
- `coo-lane-reference: existing worktree path is a symlink: <path>`, `coo-lane-reference: cannot resolve existing worktree path: <path>`, `coo-lane-reference: cannot verify existing worktree registration: <path>`, `coo-lane-reference: existing path is not a registered worktree on branch refs/heads/<branch>: <path>`, `coo-lane-reference: existing worktree is on branch <current>, expected <branch>: <path>`, `coo-lane-reference: existing worktree is dirty: <path>`, `coo-lane-reference: existing worktree is held by a live worker for <repo> <tag>: <path>`, `coo-lane-reference: branch is already checked out elsewhere: <branch>`, `coo-lane-reference: branch already exists without a reusable worktree: <branch>`: that tag cannot reuse its worktree safely. Let the live worker finish, clean the worktree with tidy, or remove the stale branch or folder by hand when nothing else uses it.
- `coo-lane-reference: cannot locate product git exclude file; refusing worktree creation`, `coo-lane-reference: cannot prepare product git exclude file; refusing worktree creation`, `coo-lane-reference: cannot write product git exclude file; refusing worktree creation`, `coo-lane-reference: cannot write .worktrees/ to product git exclude file; refusing worktree creation`: fix the clone's `.git/info/exclude` permissions, then rerun.
- `coo-lane-reference: could not create worktree from <base>`: git could not create the branch worktree. Check the base branch exists and the clone is healthy.

## Loops and cleanup

- `coo: worker list command is not configured`: set `lanes.list_cmd` in `coo.toml`.
- `coo: command not found: <command>`, `coo: command timed out: <command>`, `coo: gh command failed`: a helper command is missing, slow or failing. Check that program and `gh auth status`.
- `worker list failed; aborting run`, `ready-for-author issue list failed; aborting run`, `PR list failed; fail closed, no launches`: a loop stopped before launching anything. Check `gh`, network and `lanes.list_cmd`, then run it again.
- `coo-clean: refusing to apply: <reason>`: `state_dir is /`, `state_dir is the home directory`, `state_dir is fewer than 3 components deep`, `state_dir contains the home directory` or `no .coo-state marker in state_dir`. Set a safe `state_dir` under your home and let coo create its marker; never point it at `/` or your home folder.
- `cannot read kill_switch from config; failing closed`, `cap of <n> deletions reached`: fix config, or rerun tidy for the rest of the cap. `STANDING DOWN: kill switch present` means remove the kill switch to tidy.

## Apply guard (`coo-apply-guard.py`)

- `coo-apply-guard: refused: migration contains ROLLBACK`, `coo-apply-guard: refused: migration cannot be embedded because it opens its own transaction with BEGIN ISOLATION LEVEL`, `coo-apply-guard: refused: COMMIT found inside a line with other text; put it on its own line`, `coo-apply-guard: refused: migration is empty after stripping BEGIN/COMMIT`: edit the migration to fit the guard rules, then rerun.
- `coo-apply-guard: refused: count SQL is empty`, `coo-apply-guard: refused: count SQL must be a single statement (found an inner semicolon)`, `coo-apply-guard: refused: count SQL must start with SELECT or WITH`, `coo-apply-guard: refused: count SQL may only read (found a write keyword)`, `coo-apply-guard: refused: count SQL contains a dollar quote`, `coo-apply-guard: refused: expected output must not contain a dollar sign`: fix the count query or expected output.
- `coo-apply-guard: refused: no count SQL given; pass --count-sql and --expected, or --no-count with --reason`, `coo-apply-guard: refused: --count-sql needs --expected (the approved output)`, `coo-apply-guard: refused: give --count-sql or --no-count, not both`, `coo-apply-guard: refused: --probe-out needs --count-sql`: pass the missing or exclusive options.
- `coo-apply-guard: refused: version must be digits only`, `coo-apply-guard: refused: name must be letters, digits, _ or -`, `coo-apply-guard: refused: bad ledger table name`: fix the argument to match the rule.

## Labels, mail and demo

- `coo-labels: invalid repository name`, `coo-labels: cannot read repository config: <error>`, `coo-labels: cannot apply labels: gh is not installed or not on PATH`, `coo-labels: cannot apply <label>: <error>`, `coo-labels: gh failed for label <label> (exit <n>)`: fix the name, config, `gh` or the error shown.
- `coo-mail: bad --from seat name`, `coo-mail: bad seat name <seat>`, `coo-mail: bad note name <name>`, `coo-mail: mailbox path escapes mailbox_root`: use a short seat name without slashes or dots, and a simple `.md` file name inside the mailbox.
- `demo failed: <error>`, `demo worker failed: <error>`: the offline demo stopped. Read the error and check your Python version; report a repeatable failure as an issue.
- `bad outcome <name>`, `bad duration <value> (use 90m, 24h, 7d)`: the launch ledger received an unknown outcome or duration. Fix the value or see [launch ledger](launch-ledger.md).
