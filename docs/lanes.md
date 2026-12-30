# Worker lanes

A lane is a named kind of short-lived worker. Titles of live workers follow `<lane> <repo> <tag>`, for example `author product-a issue42` or `spec product-a issue42-spec`. The loops count live workers by parsing these titles.

## Lanes the loops use

| Config key | Role | Notes |
|---|---|---|
| `author_lane` | tier A and tier B authors | a cheaper model |
| `author_lane_big` | tier C and unspecced work | a stronger model |
| `spec_lane` | read-only spec writer | never edits, outputs one fenced ticket block |
| `reviewer_lane` | independent reviewer | tool-less if possible, reads only the diff |

The reviewer prompt includes `docs/REVIEW.md`. Optional launch outcomes can be recorded as described in `docs/launch-ledger.md`; the reference launcher does not call the ledger itself.

Model names belong in your own runtime config; coo only needs lane names. Use whatever approved-model list your org keeps, and let the reviewer family differ from the author when you can.

## The two commands you provide

The repository includes [the reference launcher](../tools/coo-lane-reference.sh), which implements both commands for one local clone and configured agent command. See [setup](setup.md) to wire it and run a live loop.

`spawn_cmd <lane> <repo> <tag> <prompt-file>`
- Create a child git worktree for `<repo>` (a clean branch from the default branch, under the repo's own `.worktrees/` or similar), start the lane's agent non-interactively with the prompt file as its brief, and set the terminal title to `<lane> <repo> <tag>`.
- For a rework, reuse an existing worktree only when it is on the requested branch, clean, and not held by a live worker for the same repo and tag. Refuse dirty or held worktrees, worktrees on another branch, and branches that exist without a reusable worktree.
- Write the agent's final output to `<state_dir>/<repo>/work/<tag>-<lane>.out`. The pipeline harvests spec output from there.
- Exit 0 on launch, 4 when this one issue's branch is stale (the loop skips it and continues), 2 when the lane is unavailable, anything else stops the run.
- Enforce caps, load and budget limits here; the loops only enforce per-repo counts.

`list_cmd`
- Print one live worker title per line. Non-zero exit makes every loop abort the run rather than guess.

## Worker rules

One worker, one decision, then exit. A worker reads only what its brief names plus live host state. It never merges, never reviews its own work, never edits outside `allowed_files`, never force-pushes. Prompts and logs pass through `coo_lib.redact` first. Finished child worktrees are removed in the same turn (`tools/coo-tidy.sh` sweeps merged branches).
