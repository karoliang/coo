# Words explained

One table for the words used in these pages. If a word in another page is missing here, that is a documentation bug.

| Word | What it means |
|---|---|
| coo | This repository: small scripts that turn a GitHub issue into a checked, reviewed, merged pull request. |
| owner (role) | The person who decides prices, legal text, money, accounts and production access. In the safety model, the owner gates are never approved by a seat. |
| repository owner (GitHub) | The GitHub user or organization that owns a repository. The guide stores it in `$OWNER`. |
| coo.toml | The local config file. coo looks for `COO_CONFIG`, then `./coo.toml`, then `~/.config/coo/coo.toml`. Keep it private. |
| `COO_CONFIG` | Environment variable that names the path to `coo.toml`. |
| seat | A long-lived coding-agent session with a job and a mailbox. coo has a CEO seat per repository and one CTO seat. |
| CEO seat | Runs one repository: roadmap, tickets, labels, closeout, and optionally `COO_SEAT=1` merges of tier A and B. |
| CTO seat | Owns the tooling, tier C reads, stamps and the final merge of tier C work. |
| worker | A short-lived agent session that does one job and exits: author, reviewer or spec writer. |
| author | A worker that changes the code for a ticket and opens the pull request. |
| spec writer | A worker that reads an unspecced issue and proposes a ticket spec block. It does not change code. |
| lane | A named kind of worker, such as `author`, `reviewer` or `spec`. Each lane has one command in `[lanes.commands]`. |
| agent program, agent command | The command configured in `[lanes.commands]` that starts a worker. `coo-init --agent-program` fills in a recipe for Claude or Codex; `other` writes a placeholder for you to edit. |
| ticket | A GitHub issue. The issue body is the specification for the change. |
| spec | The ticket body: one fenced block with `task_class`, `tier`, `allowed_files`, `check`, `expect` and optional `split`. |
| task_class | `CAN`, `NEEDS-DESIGN` or `OTHER`. `CAN` means one author can finish it in one pull request. |
| tier | The risk level from the changed paths: A is small docs or tests, B is normal code, C is high stakes. See [choose a tier](how-to/choose-tiers.md). |
| allowed_files | The list of files, at most 8, that the ticket permits a pull request to change. |
| check | One command that fails before the change and passes after it. |
| expect | The result you expect to see when the check passes. |
| split | Child ticket titles for work that needs more than 8 files or more than one pull request. |
| label | A GitHub label coo uses to show state, for example `held` or `lane-failed`. |
| ready-for-author | The label on a ticket whose spec is complete, so `coo-autofill` may launch an author for it. |
| trusted author | An issue author whose GitHub association is owner, member or collaborator, or whose issue has the trust label. |
| trust label | The label that makes an issue from another author trusted. The default is `coo-approved`. |
| product repository | A repository that coo works on, such as your project or the practice repository. |
| product clone | The local git clone of a product repository under the folder set by `site.repos_root`. |
| worktree | A second working folder attached to one git clone, so a worker can work on a branch without changing your main folder. coo puts them under `.worktrees/`. |
| product git exclude | The file `.git/info/exclude` in a product clone. coo adds `.worktrees/` there so git status ignores worker folders. |
| base branch | The branch pull requests target, usually `main`. Set by `merge.base_branch`. |
| pull request (PR) | A GitHub request to merge a branch. coo reviews and merges PRs. |
| squash | A merge method that puts all commits of a PR into one new commit on the base branch. It is the default `merge.method`. |
| exact head | The full 40-character commit id a PR points at right now. Gates and verdicts apply to one exact head. |
| gate | A rule that must pass before a merge, such as a ticket spec, green CI or a recorded verdict. |
| CI | Continuous integration: checks that run after a push, here GitHub checks on the PR head. |
| status check | A result GitHub shows on a commit or pull request. `coo-check-post` posts the `coo-check` status. |
| required check | A check name that GitHub branch protection requires. Only these names count for `coo-ci`. |
| branch protection | A GitHub rule for a branch. It can require named checks, block force-push and apply the rule to admins. |
| coo-ci | The script `tools/coo-ci.py`. It prints `ci: green` or `ci: not green: <names>` for the checks required on a PR head. |
| coo-check | The local gate script for the coo repository. It runs lint, unit tests and dry runs; a product repository uses its own `repos.check_command`. |
| review | An independent read of the pull request diff against the ticket spec. The reviewer follows [the review contract](REVIEW.md). |
| reviewer | The lane that performs the review. Its session id must differ from every recorded author session. |
| verdict | The reviewer's last line: `VERDICT: PASS`, `PASS+NOTES`, `FAIL` or `INCONCLUSIVE`, followed by the 40-character head id. |
| security lane | A lane named in `lanes.security_lanes` that reviews tier C changes for security and records a security verdict. |
| security verdict | A recorded PASS of kind `security` from a security lane at the exact head. Tier C needs one in addition to the review verdict. |
| PASS | The head passed review. `PASS+NOTES` also passes and adds non-blocking notes. |
| FAIL | The head did not pass. It blocks a merge until the code changes and a new head is reviewed. |
| INCONCLUSIVE | The review could not decide. Only a later valid PASS at the same head clears it. |
| carry | Copying a valid PASS from an earlier head to a new head after the base branch is merged in, when no changed file overlaps. |
| ledger | The verdict ledger: the local file `verdicts.jsonl`. It records authors, verdicts and carries. Keep it private. |
| launch ledger | The record of worker launches and their outcomes, used by `tools/coo_launches.py`. It is separate from the verdict ledger; see [launch ledger](launch-ledger.md). |
| author session | The session id recorded for the branch that a worker is about to change. Reviewers with the same id are refused. |
| self-review | A review whose session equals the author session. coo refuses it. |
| launch | One worker started by a loop, for example one author for one issue. |
| coo-autofill | The loop that launches author workers for `ready-for-author` issues, up to the cap. |
| rework | A new author run on an existing PR after a required check fails. `coo-pipeline` can launch one. |
| coo-pipeline | The loop that launches spec writers for unspecced issues and rework for PRs with failing required checks. |
| coo-ship | The merge script. It checks every gate at the exact head, merges, logs, then fast-forwards the product clone. |
| coo-review | The script that runs the reviewer lane in a clean worktree for a PR and records its verdict. |
| coo-check-post | The script that runs the repository check command at a PR head in a detached worktree and posts the `coo-check` status. |
| coo-allowed-files | The script that compares the changed files of a PR with `allowed_files` in its linked ticket. |
| coo-verdict | The command-line front end for the verdict ledger: record, carry and check. |
| coo-doctor | The read-only setup check. It prints one `OK` or `FAIL ...; fix: ...` line per check. |
| coo-init | The setup question tool. It writes a new `coo.toml` and never overwrites one. |
| coo-demo | The offline demo of the whole loop in a temporary folder. It needs no account or model. |
| coo-labels | The tool that prints or applies coo's standard labels on one repository. |
| coo-clean, coo-reap, coo-tidy | Maintenance tools that remove stale scratch, worktrees, logs and merged branches. They are dry runs unless given `--apply`. |
| timer | A cron line, launchd job or systemd timer that runs a coo loop on a schedule. |
| cap | A limit in `[repos.caps]`, such as how many author workers may run at once. |
| kill switch | The file `disabled` under `state_dir`. While it exists, the loop, ship, review, verdict, mail, launch-ledger write, labels-apply and cleaner tools stand down. `coo-init`, `coo-check-post`, `coo-apply-guard` and `coo-lane-reference.sh` do not check it. Read-only commands still run. |
| state_dir | The folder for coo's local state, logs and workers. `coo-init` writes `~/.coo/state`; if the key is missing, coo falls back to `~/.coo`. |
| .coo-state marker | The marker file coo creates in a safe `state_dir`. `coo-clean --apply` refuses to delete anything under a folder without it. |
| mailbox | Plain markdown notes under the mailbox folder that seats use to send each other decisions and asks. |
| dry run | A run that prints what would happen and changes nothing. |
| redaction | Replacing secret-looking text and long tokens before issue text goes into a prompt or log. |
| seat merge | A merge of tier A or B run by the CEO seat with `COO_SEAT=1`, only when `merge.seat_merge` is on and all machine gates pass. |
| CTO stamp | The CTO's review and merge approval for tier C work. A seat merge refuses tier C and files for-stamp. |
| file for-stamp | Send a change to the CTO to ask for that approval instead of merging it from a seat. |
| gate-loosening path | A file that can weaken checks, such as `.github/`, a lint config or a baseline. Mentioned by `gates.loosening_regex`. |
| `COO_ALLOW_EXTRA`, `ALLOW_EXTRA:` | A maintainer override for the outside-`allowed_files` refusal only. Set `COO_ALLOW_EXTRA=1` and start the ship note with `ALLOW_EXTRA:`; it is logged and never overrides a missing spec. |
| force-push | Rewriting a remote branch history. coo never does it. |
| admin override | Merging as a repository admin while checks fail. coo never does it. |
| migration | A database change script. The optional apply guard checks one before it is applied; see [apply guard](apply-guard.md). |
