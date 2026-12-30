# Review contract

A portable contract for every reviewer lane. Copy it to the root of a consumer repo as `REVIEW.md`, or have your reviewer prompt include it. It keeps reviews short, comparable and cheap to act on, and it never changes the verdict line the merge gate parses.

The ticket is the spec. Read its `allowed_files`, `check` and `expect` first; they are binding.

## Passes

Run these in order, over the diff and the lines around it.

1. **Correctness.** Bugs a user or caller would hit, broken edge cases, tests that would still pass if the code were wrong, references left dangling by a delete or rename.
2. **Scope.** Every changed path is inside `allowed_files`. The change does what the ticket says and no more. A generated file edited by hand is a scope finding; otherwise skip generated paths.
3. **Security and tier C.** Always for auth, row-level security, migrations, money, legal text, secrets, workflows and customer-facing paths. Otherwise only when the diff touches input handling or access. Look for authorization and tenant isolation gaps, injection, secrets in code or logs, workflow permissions and triggers, and migrations that lose data or lock tables.

## Severity

- **Important** blocks the merge: a correctness bug, a scope breach, a security or data risk, a check the ticket demands that fails or is missing. Only an Important finding can produce FAIL.
- **Nit** is style, naming, a small cleanup or a wish. A Nit never causes FAIL. Report at most 3 Nits, the most useful ones, after the Important findings. Drop the rest.

## Findings

One line each: `Important:` or `Nit:`, then `file:line`, a short problem, and ` -> fix: ` with a one-line fix. A finding needs evidence (the command you ran and the relevant output, or a quoted line). No evidence, no finding. A rework author should be able to fix everything in one launch from this list alone.

## Verdict

The last line of the output is exactly:

```
VERDICT: PASS|PASS+NOTES|FAIL|INCONCLUSIVE <40-char head sha>
```

The merge gate parses the line case-insensitively; uppercase matches the generated reviewer prompt.

- PASS: no findings. PASS+NOTES: Nits only. FAIL: at least one Important finding. INCONCLUSIVE: you could not run what was needed (say why); it is never a pass.
- Review the exact head you were given and write one verdict line only.

## Re-review

When the author reworked after your FAIL, check only the new commits since the head you reviewed, and whether each earlier Important finding is fixed. Do not add new Nits and do not reopen settled points. Raise a new Important only if the new commits introduce it.

## Independence

The reviewer is a separate session from the author and never reviews its own work (see `review-tiers.md`).
