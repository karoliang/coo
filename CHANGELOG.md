# Changelog

Keep a Changelog headings, semantic versioning. Entries are one to three lines.

## [Unreleased]

- Refuse an empty diff at the merge gate: `coo-allowed-files.py` rejects a PR with zero changed files, and `coo-ship.sh` applies the shared `finished_job` check so an empty PR, files outside `allowed_files`, or missing, pending or failing required checks are refused; the outside-files override never bypasses an empty diff or missing checks; advisory checks stay ignored when no required check list is configured.
- Require a finished author job to pass one shared check: a PR exists, has changed files, a complete file list inside `allowed_files`, and green required checks; autofill retries a failing PR and records `pr_opened`, `failed` or `no_change` in the optional launch ledger.
- Fail closed in `coo-ship` when `tier.repo_globs` has an invalid shape or tier classification fails.
- Rename the test-only fake `gh` `FAKE_GH_STATE` variable outside the `COO_` prefix so smoke and demo workers keep their fake state after the lane environment scrub; reset smoke per-check product branches and worktrees and add a worker environment test.
- Print which `coo-check.sh` step is running before the unit tests and name the interrupted step on Ctrl-C or timeout; run review tests with the current interpreter even when `python3` is absent from `PATH`.
- Add short how-to pages for agent programs, tickets, adding repositories, timers, stopping, failed reviews and checks, tiers, limits, seats, updating, and removing coo.
- Let the doctor accept launchd and systemd timers as well as cron lines.
- Add `docs/troubleshooting.md` with every stop message, its meaning and the fix, and a test that compares the list with the tools.
- Add `docs/words.md`, a one-table glossary, `docs/faq.md` on safety, cost, rights and what coo never does, and `docs/README.md` an index with three paths: look, set up, run already.
- Remove a duplicate worktree exclude helper, unused helpers, a dead config key and a source-text assertion; add `docs/tuning-log.tsv`.
- Remove an unused `git` helper and `subprocess` import from the verdict ledger.

## [0.2.0] - 2026-12-30

- Public release preparation: public CI triggers and matrix, CODEOWNERS and security contact, neutral licence copyright line, README status.
- Print full output of a failed `coo-check.sh` step and remove fixed-sleep races from lane tests.
- Add `tools/coo-demo.py`, an offline loop demo, and reduce the README first screen to the short guide with details in `docs/how-coo-works.md`.
- State the Python 3.11+ requirement beside the demo and fail clearly before the demo starts on older Python.
- Ignore configured coo worktrees during ship fast-forward checks and exclude product worktrees locally.
- Configure product checks, clean and fast-forward product clones after merges, and default state paths under `state_dir`.
- Keep `COO_*` placeholders literal in configured lane commands and clarify setup labels, Python login-shell checks, and shipping.
- Create the configured trusted label with `coo-labels` and remove clean merged-head worktrees after `coo-ship` succeeds.
- Tell users to retry shortly only when a successful autofill fetch finds no ready-for-author issues.
- Add `tools/coo-review.py` to run an independent reviewer lane and record its verdict at the exact PR head.
- Clear inherited `COO_*` variables from reference lane workers, keeping only the six documented worker variables.
- Add `tools/coo-check-post.py` to run and post the `coo-check` gate at a PR head.
- Fetch issue and PR author trust fields through REST, validate fake `gh` JSON fields, and audit tool queries against `gh` 2.108.
- Refuse author lane launches without an allowed local clone identity and run author checks after committing.
- Add an offline publish preflight, standard label bootstrap tool, and publish checklist.
- Add an offline live smoke harness with a temporary bare remote and fake `gh` state.
- Add reference lane spawn/list commands and setup guide, and reject migrations that open their own isolation-level transaction.
- Added clear Python version and missing command errors, safe worker-list skips, and rough-edge coverage.
- Reference lane reworks reuse a clean, unheld worktree on the requested branch and reject dot-only lane, repo, and tag names.
- CI runs on `push` and `pull_request` across Ubuntu and macOS with Python 3.11, 3.12, 3.13 and 3.x.
- Update behind PR branches before shipping, re-check the new head, and record carried verdicts with both heads.
- Add `tools/coo-init.py` to ask seven setup questions, validate the answers, and write a new `coo.toml` without overwriting an existing file.
- Add `tools/coo-doctor.py` to check tools, sign-in, rights, clones, git name, labels, branch protection, lane commands, timers, and disk with read-only OK or repair lines.
- Add `docs/getting-started.md` with a tested practice path from an empty folder to a merged pull request, plus `examples/practice/` with tier A, tier B, and refused tickets.
- Move detailed configuration, state paths, lane contracts, labels, branch protection, timers, and doctor notes into the rewritten `docs/setup.md` reference.
- Add a success line to `tools/coo-check-post.py` so the practice guide shows a clear result.

### Added
- `tools/coo_launches.py`: launch outcome ledger and report (`docs/launch-ledger.md`).
- `tools/coo-apply-guard.py`: builds a migration apply file that first runs the approved count query and aborts on a mismatch (`docs/apply-guard.md`).
- `docs/REVIEW.md`: portable reviewer contract, referenced from the worker skill and review tiers.

## [0.1.1] - 2026-12-20

### Security
- `coo-clean --apply` refuses unless `state_dir` is safe and holds the `.coo-state` marker coo created.
- `coo-reap` fails closed when it cannot count unarchived commits.
- Rework only for same-repo PRs by trusted authors; `coo-allowed-files` trust-checks the ticket and refuses a truncated file list.
- Tier C refuses when `lanes.security_lanes` is empty. `coo-ship` also checks base branch and head repo, and fails closed on unreadable config.
- CI gate counts only the required check names (branch protection, else `checks.required_fallback`).
- Repo lint also scans file names and commit names and messages; `trust` arguments are required.
- `coo-tidy` has a per-run cap.

## [0.1.0] - 2026-12-20

### Added
- Ticket-is-the-spec delivery workflow: tier classifier, spec parser, autofill and pipeline loops, ship, verdict ledger, mailbox.
- Trust gate: automation acts only on issues from owner, member or collaborator, or carrying a maintainer label.
- `coo-ship` enforces on every merge: exact head, allowed_files, CI green, verdict by a non-author, security verdict for tier C.
- Author recorded in verdict rows; self-review refused in code.
- Runtime tidy: worktree reaper, scratch cleanup, log rotation, mailbox archive, disk alarm, stale-lane report (all dry-run by default).
- Repo hygiene: CI, lint, secret scan, private-identifier denylist, SECURITY, CONTRIBUTING, templates.
