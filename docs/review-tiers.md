# Review tiers

The tier is set by `tools/tier.py` from the diff paths. Never by hand. If unsure, tier up. The highest tier among all changed paths wins. A ticket may claim a tier; the pipeline takes the higher of the claim and the computed tier.

| Tier | Paths | Gate |
|---|---|---|
| A mechanical | 1 to 3 files, every one docs or tests, no logic | CI green plus deterministic gates. `coo-ship` still wants a recorded verdict at the head from a non-author.  Sampling a share of tier A for independent review, and demoting an author after a failed sample, is policy for the CTO and is not automated. |
| B normal code | everything else | CI green plus one independent non-author review at the exact head |
| C high stakes | migrations or SQL, auth and access policy, money, legal, secrets, CI workflows and `.github/`, deploy config, dependency manifests, workflow gate code, configured repo globs | independent review at the exact head, plus a recorded security verdict from a different reviewer session at the exact head, plus the CTO stamp (a seat merge refuses tier C and files for-stamp) |

Executable code under `docs/` is code, not documentation (tier B). `[tier.repo_globs]` adds org-specific tier C paths that both `coo-pipeline` uses when it proposes a spec and `coo-ship` applies at the merge gate.

## Independence

- An author never reviews its own work.
- The reviewer is a separate session that did not write any reviewed byte. The same model family is allowed.
- A reviewer whose ACCEPT was later overturned does not review the next attempt of the same task.
- Independence is enforced in code. The author session of every branch is recorded in the ledger (`coo-verdict.py author`; autofill and pipeline do it at launch). `record` requires `--reviewer` and `--author` session ids and refuses equal ones; `check` ignores any verdict whose reviewer is a recorded author of the branch, and refuses a branch with no recorded author.
- Verdicts are recorded per exact head: `VERDICT: PASS <sha40>` as the last line of the review output (matched case-insensitively), then `tools/coo-verdict.py record`. Tier C needs a second read recorded with `--kind security` from a lane in `lanes.security_lanes`. The review and security PASS rows at the exact head must name two different reviewer sessions (compared case-insensitively), including when a verdict is accepted through a carry row, which compares the source rows. `tools/coo-review.py REPO PR --kind security [--lane LANE]` selects a security lane, uses a distinct reviewer session id that includes the kind, and runs the linked ticket's `check` command in the clean review worktree before recording; it records nothing when the spec or check command is missing or the check fails. Any FAIL at a head blocks until the code changes. An INCONCLUSIVE is cleared only by a later valid PASS at the same head.
- A verdict on an earlier head carries only across pure merges of the base branch (each commit walked is a two-parent merge whose tree equals the merge of its parents).

## Review contract

Every reviewer lane follows `docs/REVIEW.md`: three passes (correctness, scope against `allowed_files`, security for tier C), severity Important or Nit, at most 3 Nits, each finding as `file:line` plus a one-line fix, the same verdict line as above, Nits never cause FAIL, and a re-review that checks only the delta plus the earlier Important findings.

## Seat merge

When `merge.seat_merge = true`, a CEO seat may run `COO_SEAT=1 tools/coo-ship.sh` for tier A or B only, and only when every machine gate passes: a linked ticket whose `allowed_files` cover the diff, a valid PASS verdict at this head from an allowed review lane (tier B), no gate-loosening paths, and all non-advisory checks green. Every gate except the seat-only ones applies to every merge, seat or not (see the header of `tools/coo-ship.sh`). Anything else is filed for the CTO stamp.
