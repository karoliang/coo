# Tidy standard

Principle: every operation converges on the right state however often it runs and wherever the last run stopped. Anything a
run leaves behind (a lock, a temp file, a claimed job, a half-written message) must be recognisable as stale by the next run
from evidence on disk. A cleaner touches a fixed set of places, is dry-run by default, and checks liveness first.

Part A is the repository itself. Part B is what coo does to your machine. Part B lists what is implemented now and what is not.

## Part A: the repository

Enforced by `tools/coo-lint-repo.py` (run in `tools/coo-check.sh` and CI) unless noted.

- Layout. Root holds only the files on the allowlist in the lint (README, LICENSE, SECURITY, CONTRIBUTING, CHANGELOG, VERSION,
  `coo.example.toml`, `pyproject.toml`, dotfiles) plus `tools/`, `skills/`, `docs/`, `tests/`, `.github/`.
- Names. kebab-case for tools, docs and skills; snake_case for importable Python modules; one executable per verb in `tools/`.
- Size. No file over 500 KB, no binaries. Python and shell files at most 400 lines, a `SKILL.md` at most 150, a doc at most 200,
  the README at most 200. Long reference material goes in its own doc and is linked.
- Never committed: `.env*`, `coo.toml`, state and log directories, `*.log`, `*.out`, `*.lock`, `*.bak`, `*.orig`, key files,
  `verdicts.jsonl`, decision logs, mailbox contents, worktree directories, caches, absolute home paths, private hostnames,
  personal emails. The lint reads generic patterns from `.github/private-denylist.txt` and, optionally, your own private list
  from `.github/private-denylist.local` (gitignored) or `COO_DENYLIST_EXTRA`.
- Commit identity. Every author and committer email in history must match `.github/allowed-authors.txt`.
- Style. No em-dashes in markdown, absolute ISO dates, one concept per doc. `ruff` (syntax and unused names only) and
  `shellcheck` are clean; stdlib-only Python.
- Versioning. `VERSION` is plain semver and has a `CHANGELOG.md` section. While 0.x, config-key or ticket-format changes are
  MINOR and everything else PATCH.
- Not yet automated: link and doc-count drift checks, a workflow linter, branch protection settings. Set required checks
  (`check`, `lint`, `secrets`, `repo-lint`) and no force-push on `main` by hand.

## Part B: runtime

Ground rules, true of every cleaner below.

1. coo writes only under `state_dir`, the mailbox, its ledger and decision log paths, and each repo's `.worktrees/` directory.
2. Dry run unless `--apply`. Under the kill switch the cleaners refuse `--apply` with `STANDING DOWN` and still allow a dry run.
3. Liveness before deletion. A path is live when a worker title from `list_cmd` mentions it, or when anything under it changed
   in the last hour. Unknown liveness (the worker list or `gh` failed) means skip, never delete.
4. Never `--force`, never `git clean`, never `rm -rf` on a path that is not a strict descendant of the root being cleaned.
   Symlinks are never followed. The verdict ledger, decision log, mailbox, kill switch and logs directory are protected, and so is every review output file that a ledger row points at (verdict checks re-read it).
5. Safe while loops and workers run: each deletion re-checks the path's age immediately before acting.
6. One log line per action in `<state_dir>/logs/tidy.log`; a per-run cap bounds the damage of a bad rule.

### Implemented

| Tool | What it does |
|---|---|
| `coo-reap.py` | Worktree reaper over `git worktree list --porcelain`. Considers only worktrees inside `<repo>/<tidy.worktree_dir>`. Removes one only when it is clean, idle for `worktree_min_idle_hours`, has no live worker and no open PR, and its work landed (HEAD is in the default branch, or a merged PR for the branch has exactly this HEAD). Commits that exist on no remote are first kept under `refs/archive/<date>/<branch>`. `git worktree remove` without `--force`; if git refuses, the directory is left. Cap `max_worktrees_per_run` (20). Unmerged, dirty, locked, detached, live and open-PR worktrees are skipped. `--stale` reports lanes with a live worker but no activity for `stale_lane_minutes` and, with `--apply`, mails the repo's seat once per lane. |
| `coo-clean.py scratch` | Old worker prompt and output files under `<state>/<repo>/work` (`work_days`), stale directories under `<state>/runs` and `<state>/tmp` (`tmp_hours`), leftover `*.tmp` files over an hour old, stale `*.lock` files whose pid is dead. |
| `coo-clean.py logs` | Copy-truncate any log over `log_max_mb`: the cut part is gzipped to `logs/archive/`, the last 1 MB stays in the same file so append writers keep working; keeps `log_archives` archives per log. |
| `coo-clean.py mailbox` | Moves read notes older than `mailbox_archive_hours` to `<seat>/archive/<YYYY-MM>/`. Never deletes, never touches unread notes. |
| `coo-clean.py disk` | Compares free space under `state_dir` with `disk_soft_gb` and `disk_hard_gb`. Exit 0 ok, 3 soft, 4 hard; `--apply` leaves one note for the `cto_seat`. A soft alarm halves scratch retention in `all`. |
| `coo-tidy.sh` | Deletes local branches already merged into origin's default branch (`git branch -d`), skipping any checked out in a worktree. |

Run `coo-reap.py`, `coo-clean.py all` and `coo-tidy.sh` from your own timer (cron or launchd), with `--apply` once the dry-run
output looks right. Suggested cadence: every 15 minutes for the reaper and `--stale`, daily for `all`.

### Not implemented yet

- Ownership markers inside worktrees and a manifest of what coo created. The reaper relies on location, state and liveness.
- Deleting remote branches, and refusing new spawns when the disk alarm is hard (the alarm is reported; your `spawn_cmd` can read the
  `coo-clean.py disk` exit code).
- Compacting `decisions-log.md` and the verdict ledger by year, a per-worktree size cap, automatic relabelling of ghost claims.
- A test that classifies every path coo creates under `state_dir` and requires a retention rule for it.
