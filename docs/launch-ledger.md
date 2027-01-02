# Launch outcome ledger

Cost and speed problems in a worker fleet are guesses until every launch has a recorded outcome and a reason. The ledger is one append-only file with two kinds of lines: a launch line when a worker starts and an outcome line when it ends or is refused.

File: `site.launches_file` if set, else `<state_dir>/launches.jsonl`. Plain local file, mode 0600, no prompt text and no secrets.

`read()` currently loads the whole ledger file for every outcome. That is fine for now. The file may be cut (rotated) by month if it grows large.

## Lines

```
{"ev":"launch","ts":..,"id":..,"repo":..,"lane":..,"tag":..,"worktree":..,"terminal":..,"pid":..}
{"ev":"outcome","ts":..,"id":..,"repo":..,"lane":..,"tag":..,"outcome":..,"reason":..,"pr":..,"verdict":..}
```

`outcome` is one of `pr_opened`, `verdict_written`, `no_change`, `refused_by_governor`, `failed`, `timeout`, `killed`. `reason` is short ("stale branch", "check failed", "rate limit after retries", "load too high"). A refusal before launch is an outcome line with a null `id`.

## Wiring

The reference launcher in `tools/coo-lane-reference.sh` does not call `coo_launches.py`; it works without this ledger. To collect launch outcomes, wire these calls into your own `spawn_cmd` and worker finish path.

- Your `spawn_cmd` calls `tools/coo_launches.py launch ...` just before it starts the worker and keeps the printed id.
- When it refuses (kill switch, caps, load, budget) it calls `coo_launches.py refuse ... --reason "..."`.
- The worker's finish step (or a thin wrapper) calls `coo_launches.py outcome --id ID --outcome ...`: `pr_opened` with `--pr`, `verdict_written` with `--verdict`, `no_change` for a clean tree, `failed` or `timeout` with a reason.
- Every call is best effort; add `|| true` so logging can never block a launch.

`coo-autofill` also records outcomes when it observes a finished author run: `pr_opened` (with the PR number) only when the shared finished-job check passes, `failed` with a short reason when the PR is empty, out of scope, or not green, and `no_change` when there is no PR and the branch has no commits. It links the outcome to the latest waiting launch line for the repo and tag, or writes a launch line first when the spawn command did not. The ledger is optional: a missing or unwritable ledger never breaks autofill.

## Report

`tools/coo_launches.py report --window 24h` prints, per repo and lane: launches, refused, how many ended in a PR or a verdict (the share), the outcome counts, and the top failure reasons. A launch with no outcome after `--sweep` (default 8h) is counted as killed in the report; nothing is written back. Fix the top reason first, then read the report again.
