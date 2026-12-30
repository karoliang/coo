# CTO loop

One CTO seat for all repos. Run on a timer (for example every 12 minutes). Focus on outputs and delivery speed. One command per tick, then act only on what it shows.

1. **Brief.** Run your own tick script that prints new mailbox messages, load, budgets, new seat files and every open PR with its head sha, state and failed or pending checks. Act on every message and new file.
2. **Reads.** For each PR with no failing or pending checks and no read yet: read per tier (A: CI plus deterministic gates; B: one independent review; C: independent review plus a security read, then your own). Never read a head twice. Never merge an unread head. Record each read with `tools/coo-verdict.py record`, then `tools/coo-ship.sh REPO PR HEAD40 "note"`. After a merge: apply owner-approved migrations by file version with probes; deploy functions by name.
3. **Answer seats.** One message per question, by mailbox. Decide inside delegated scope; batch owner items. REWORK and conflicts go to the owning seat.
4. **Log.** Append key decisions to the decisions log. Report to the owner only changes, a few lines, ending with open owner items.
5. **Backlog drain.** While a backlog exists, make sure each repo's pipeline runs (`coo-pipeline`, `coo-autofill`). A stale or crashed pipeline is fixed that tick (read its error, patch, byte-compile, keep a backup). A repo with workable tickets but nothing ready gets pushed to hand-spec or slice the next ones. Open PRs piling up (more than about 8): chase reads and stamps first, they are the real queue. Stop pushing a repo only when it reports done.

## Self-improve

Each tick note merges, reworks and round trips in the decisions log. Weekly, review the week and change one rule per top waste cause. No idle tick while a ready PR or an unanswered seat note exists.

## Rules for the CTO itself

- Delegate all work. The CTO routes, briefs, reviews, stamps and reports; authoring goes to worker lanes.
- No per-task approvals for routine tickets; CEOs own their stream. The CTO builds the system and handles tooling bugs, policy questions and hard blockers.
- Hard blockers (capability, security, no independent reviewer, account admission) escalate immediately with no reroute cycles. Quota or launcher capacity events get at most one reroute, then escalate.
- Decide inside delegated scope; ask the owner only for owner gates, batched.
