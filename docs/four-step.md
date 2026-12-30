# The four-step flow

Routine tickets run four steps. The ticket is the spec; the allowed files and check command in it are binding.

1. **Ticket.** The issue body carries one fenced block:
   ```
   task_class: CAN            # CAN | NEEDS-DESIGN | OTHER
   tier: B                    # A | B | C, a claim; the merge script recomputes it from paths
   allowed_files: src/a.py, tests/test_a.py (new)     # at most 8, real paths, new files marked
   check: pytest tests/test_a.py                      # fails before, passes after
   expect: the observable outcome
   split: none                # or child ticket titles when the work is bigger
   ```
   Tier A and B need no separate design document and no spec read. Tier C keeps a draft and an owner or CTO hold. More than eight files means split.
2. **Author.** Dispatch is automatic by tier and size (`lane_for` in `tools/coo-autofill.py`). The author runs its own check and gets at most two rework attempts before the ticket is labelled `held`.
3. **CI and review.** CI must be green. The tier comes from `tools/tier.py` on the diff paths. See `review-tiers.md`.
4. **Merge and close.** `tools/coo-ship.sh` merges with the exact head sha. The PR body says `Closes #N`, so the merge closes the ticket. Then live verification and closeout.

## Ticket rules learned the hard way

1. A correction goes in the ticket body. The author reads only the body, so a comment or an earlier PR never reaches it.
2. A rejected PR must be closed so the next attempt can build. An open PR on the same issue blocks a new author.
3. The ticket check includes the repo's own CI lints, so red CI is caught before the PR.
4. Verdict comments carry the full 40-character head sha.
5. Ticket body at most 12 KB, check line at most 3 KB, PR at most 30 files unless a CTO-approved cap exception names the exact files.

## Labels carry state

`backlog`, `ready-for-author`, `lane-claimed`, `lane-failed`, `needs-spec`, `spec-proposed`, `held`, `owner`, `blocked`. Read state live from the host; keep no cache or summary that can go stale.

## Merge method

`merge.method` in the config is `squash` (default), `merge` or `rebase`. Pick one per org and keep it. `coo-ship` always passes the exact head sha, so a PR that moved after review is refused whatever the method.
