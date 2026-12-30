# Union flow

A pattern, not a requirement: nothing in coo enforces it, and single-ticket PRs remain the baseline that every tool supports. Use it to drain a backlog of small tier A and B tickets. (The description is derived from a short standing rule and is deliberately brief.)

Idea: many small tickets become one union PR per batch instead of many tiny PRs, so review and CI cost is paid once per batch rather than per ticket.

1. The CEO groups related, non-conflicting `ready-for-author` tickets (same area, disjoint `allowed_files`) into a batch.
2. One author lane takes the batch on one branch and one PR whose body lists every `Closes #N`.
3. The union of the `allowed_files` is the binding file list; the tier is computed over the union.
4. One independent review of the whole diff, a cheaper reviewer for tier B, a stronger second review for tier C.
5. Merge once with `coo-ship`. Each ticket's check command must pass in the PR.

Exceptions, always single-ticket: migrations, workflows, auth, access policy, money, secrets, and anything owner-gated or spec-gated. Keep batches small enough that one reviewer can hold the whole diff.
