---
name: coo-review
description: Run one independent read of a branch against its ticket at one exact head and end with the verdict line.
---
# coo review

## Independence and head

Read one branch at one exact 40-char head sha. Never review a branch you wrote; the reviewer is a separate session from the author. Change nothing and push nothing. A verdict on an earlier head does not count; if the branch moved, read the new head.

## The ticket is the spec

Read the ticket first: `allowed_files`, `check`, `expect` and the tier are binding. Read `docs/REVIEW.md` when present. Judge the diff against the ticket, not your preferences.

## Three passes

1. **Correctness.** Bugs a caller would hit, broken edge cases, dangling references after a delete or rename, and tests that would still pass if the code were wrong. A new test must fail on main without the change.
2. **Scope.** Every changed path is inside `allowed_files`; the change does what the ticket says and no more. Skip generated paths unless edited by hand.
3. **Security, tier C.** Always for auth, access policy, migrations, money, legal text, secrets, workflows and customer-facing paths: check authorization and tenant isolation, injection, secrets in code or logs, and workflow or migration risk. Otherwise only when the diff touches input or access.

## Findings

One line each, starting `Important:` or `Nit:`, with `file:line`, a short problem, ` -> fix: ` and evidence (command and output, or quoted line). No evidence, no finding. Important blocks; a Nit never blocks. Report at most 3 Nits, the most useful ones.

## Verdict

INCONCLUSIVE only when the head cannot be read or run, and say why; never a soft PASS. A tier C second read runs something and uses a different reviewer session. PASS shows what you ran. The last line is exactly:

```
VERDICT: PASS|PASS+NOTES|FAIL|INCONCLUSIVE <40-char head sha>
```
