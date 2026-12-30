# Fix a failed review or a red check

A pull request is not ready while a required check is red or a review says
`FAIL`. Read the reason, change the branch, and run the gates again. Do not
merge with admin override and do not force-push.

Run the commands on this page from your coo clone.

## Find out what failed

List the checks on the pull request:

```bash
OWNER="$(gh api user --jq .login)"
gh pr checks 1 --repo "$OWNER/coo-practice"
```

Look for the check whose result is not a pass. The check name must match the
required check in branch protection, usually `coo-check`. To see the local
test output, run the check again:

```bash
python3 tools/coo-check-post.py coo-practice 1
```

The command prints the project test output and posts the result to GitHub.
If it fails, read the last lines of the test output for the failing test.

If a review failed, read the reviewer output file for the pull request:

```bash
sed -n '1,160p' "$HOME/.coo/state/coo-practice/work/pr1-reviewer.out"
```

The file name ends in the reviewer lane name. For the default setup it is
`reviewer`. A failed review lists `Important:` findings with a file and line,
and a one-line fix. Fix every Important finding. Nits do not block a merge.

## Fix and push

Open the pull request branch in your clone or ask an author worker to make
the fix. Keep the change inside the ticket's `allowed_files`. Do not edit the
review file or the verdict file by hand.

Commit and push to the same branch. Do not force-push. If the base branch
moved, merge the base branch into your branch instead of rebasing a pushed
branch.

## Run the gates again

Run the check and post its status again:

```bash
python3 tools/coo-check-post.py coo-practice 1
python3 tools/coo-review.py coo-practice 1
```

The reviewer reads the new pull request head. A pass on the old head does
not count for the new code. Then run the merge command from section 14 of
[getting started](../getting-started.md#14-merge-the-pull-request).

## A check that stays red

The pipeline can send an author back to a pull request whose required check
has failed for long enough. Run one pipeline pass by hand to see its plan:

```bash
python3 tools/coo-pipeline.py --repo coo-practice
```

The run prints what it changed and stops after the configured cap. If it
says a rework is stuck, the same head failed after the allowed attempts.
Read the failing test, fix it by hand or rewrite the ticket, and push a new
commit. A ticket with a `held` or `blocked` label is not picked up again
until you remove the label or change the ticket.

If the check command itself cannot start, run the doctor. It names a missing
program or a bad setting:

```bash
python3 tools/coo-doctor.py
```

Do not weaken a required check, branch protection, or the allowed files list
to get a merge. If a gate is wrong, fix it in its own ticket and follow the
review tier rules in [choose a tier](choose-tiers.md).
