# How coo works

This page holds the longer explanation moved out of the README. For setup steps, see [getting started](getting-started.md); for every setting, see [setup](setup.md).

Status: pre-1.0 (see `VERSION`). coo is extracted from a working setup, so expect rough edges and read `docs/` and [SECURITY.md](../SECURITY.md) before trusting any default. The gates are tested offline against fixtures and temporary git repositories; the live loops have also been exercised from ticket to merge against a practice repository.

## Roles

| Role | Count | Owns |
|---|---|---|
| Owner | you | money, legal, production, credentials, sudo and app grants (the owner gates) |
| CTO seat | 1 | technical decisions, tier C reads, review stamps, merges, the tooling itself |
| CEO seat | 1 per product repo | roadmap, tickets (the spec), labels, closeout for that repo |
| Worker lanes | many | short-lived authors, reviewers and spec writers, each in its own child git worktree |

Seats are long-lived coding-agent sessions. Workers are not: one worker, one decision, then it exits. Seats talk to each other through plain-file mailboxes ([mailbox](mailbox.md)), hub and spoke: repos talk to their CEO or the CTO, never to each other.

## The loop

1. Ticket. The ticket body is the spec: `task_class`, `tier`, `allowed_files`, `check`, `expect`. No separate design doc for tier A and B.
2. Author. `coo-autofill` keeps author lanes full from `ready-for-author` tickets. The author runs the ticket check itself and gets at most two reworks before the ticket is held.
3. CI and review, by tier. Tier is computed from the diff paths, never set by hand. A: CI plus a recorded verdict from a reviewer other than the author. B: one independent review. C: independent review plus a recorded security verdict; the CTO reviews and merges it (a seat merge files for-stamp).
4. Merge and close. `coo-ship` verifies the exact head sha, applies every gate, merges (squash by default, configurable), logs. The PR closes the ticket.

`coo-pipeline` writes specs for unspecced issues and sends authors back to PRs whose required checks fail. `coo-reap`, `coo-clean` and `coo-tidy` remove finished worktrees, stale scratch, old logs and merged branches ([tidy](tidy.md)). Run them on a timer; they make no model calls of their own and are dry-run unless `--apply`.

## Quickstart commands

```bash
cp coo.example.toml coo.toml        # edit org, repos_root, repo names, lane commands
export COO_CONFIG=$PWD/coo.toml
tools/coo-check.sh                  # syntax, unit tests, dry-run of every loop; no network needed
python3 tests/smoke/smoke.py        # temporary bare remote and fake gh live-loop smoke
python3 tools/tier.py docs/a.md src/auth/login.py     # prints the tier and why
python3 tools/coo-autofill.py --repo product-a --dry-run
tools/coo-ship.sh --dry-run product-a 12 <head-sha> "free-text note for the log"
```

coo includes a reference worker runtime and also lets you provide two commands named in `[lanes]`: `spawn_cmd` (start `<lane> <repo> <tag> <prompt-file>` in a fresh child worktree) and `list_cmd` (print one live worker title per line, `<lane> <repo> <tag>`). See [lanes](lanes.md). Any terminal multiplexer or agent orchestrator can back them.

The reference spawn/list implementation is [tools/coo-lane-reference.sh](../tools/coo-lane-reference.sh). Follow [getting started](getting-started.md) to configure it and run one live loop; every setting is in [setup](setup.md).

See the [local smoke guide](smoke.md) for the offline live-loop harness.

Requirements: Python 3.11+ as `python3` on your `PATH`, bash, git, and the GitHub CLI (`gh`) authenticated for your org. Run `gh auth setup-git` once so `git clone` can use that login.

## Safety model

- Who can drive an agent. Automation acts only on issues written by an owner, member or collaborator, or labelled by a maintainer (`[security]` in the config, default label `coo-approved`). A stranger's issue never reaches a spec or author worker, and rework only runs for same-repo PRs by trusted authors. "Trusted" means holding a repository role, not necessarily write access. Issue text is passed through a redaction helper before it goes into any prompt.
- What `coo-ship` enforces on every merge, seat or not: exact head sha, a ticket spec whose `allowed_files` cover the diff (no spec means refusal), required CI green, and a recorded review verdict at that head from a reviewer other than the recorded author. Tier C additionally needs a recorded security verdict from a configured `lanes.security_lanes` (refused when none is set); a seat merge refuses tier C and gate-related paths, so those go to the CTO for the stamp and merge. The PR must target the configured base branch from the same repository, and only the required check names count. The merge note unlocks nothing.
- Independence is enforced in code: verdict rows carry author and reviewer session ids, equal ids are refused, and a reviewer who is a recorded author of the branch does not count. The ledger is a plain local file, so keep it private to the CTO seat and keep branch protection on as a backstop.
- Owner gates never self-approve, at any confidence: money or paid services, credentials, legal text, production beyond the normal deploy of an accepted merge, GitHub app grants, sudo, lowering a security floor, customer commitments, destructive production data.
- Never force-push, not even with lease. Merge the base into the branch instead of rebasing pushed branches. Never merge with admin override.
- Secrets are never put in prompts, tickets, logs or this repo. Repo lint and gitleaks guard the repo side.
- While the kill-switch file (config `kill_switch`) exists, these tools print `STANDING DOWN` and stop: the loops, `coo-ship`, `coo-review`, the verdict ledger, the mailbox, launch ledger writes, `coo-labels --apply` and the cleaners (`--apply`). `coo-init`, `coo-check-post`, `coo-apply-guard` and `coo-lane-reference.sh` do not check it. Read-only commands and dry runs still work.
- Mailbox seat names are validated (no path separators) and every write is atomic.
- If unsure, tier up.

## Layout

```
coo.example.toml   all site specifics (org, paths, lane commands, caps, trust, tidy)
tools/             coo scripts for gates, ship, review, checks, setup, loops, ledgers, mail and cleaners
skills/            ceo, cto, worker agent skills (SKILL.md)
docs/              guides and reference pages; start at docs/README.md
examples/          practice repository and tickets for getting started
tests/             stdlib unittest, fixtures, temporary-git-repo tests for the cleaners
.github/           CI, issue and PR templates, CODEOWNERS, lint denylist
```

Contributing: [CONTRIBUTING.md](../CONTRIBUTING.md). Security: [SECURITY.md](../SECURITY.md). Changes: [CHANGELOG.md](../CHANGELOG.md).
Maintainers: see the [release checklist](publish-checklist.md).

## License

MIT. See [LICENSE](../LICENSE).
