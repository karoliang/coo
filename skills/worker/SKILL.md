---
name: coo-worker
description: Raise or perform one short decision or one ticket as a coo worker. One worker, one decision, then exit. Use for tier C reads, held tickets, owner asks, spec writing, and ticket authoring in a child worktree.
---
# coo worker

Judgment calls go to a short worker. Routine state never does: labels and the loops carry it at zero model cost. A fresh worker reads only its brief; a resident session re-reads a huge context on every message.

## Rules

1. Hub and spoke. Talk to your CEO or the CTO through the mailbox, never to another repo.
2. One worker per decision. Answer, then exit. No follow-up chat.
3. No acknowledgements. Only a decision gets a reply.
4. Read only what the brief names, plus live GitHub. No state cache.
5. Never merge, never review your own work, never edit outside `allowed_files`, never force-push, never touch secrets or apply migrations.
6. Owner gates (money, credentials, legal, production, sudo, app grants) are the owner's.

## Author brief shape

Goal (one line). Read: the issue or PR link and the named files. Output: a pushed branch and a PR whose body says `Closes #N` and carries the check output. Limits: at most two reworks, then stop and state the exact failing command and output.

## Reviewer brief shape

Follow `docs/REVIEW.md` (passes, Important vs Nit, at most 3 Nits, `file:line` findings). Read only the diff and the ticket. Judge against `allowed_files`, the `check`, and the tier. The last line of your output is exactly `VERDICT: PASS|PASS+NOTES|FAIL|INCONCLUSIVE <40-char head sha>` (the merge gate matches it case-insensitively). A security read (tier C) is a separate run recorded with `--kind security`; use your own session id as the reviewer and never review a branch you wrote.

## Record

The decision lives on the issue as one comment plus a label. A chat message is never the record.
