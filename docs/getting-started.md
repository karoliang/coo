# Getting started

This guide takes one practice ticket from an empty folder to a merged pull
request with coo. You need a Mac or Linux computer with Python 3.11 or newer
as `python3`, plus `bash`, `git`, the GitHub CLI (`gh`), and an agent program.
Windows with WSL is untested. Each step has a command, what you should see,
and what to do instead or after a problem. Run the steps in order in one
terminal.

## 1. Check the tools and sign in to GitHub
```bash
python3 --version
git --version
bash --version | head -1
gh --version | head -1
gh auth status
```
You should see Python 3.11 or newer and a version for each tool, and
`gh auth status` should say you are logged in. If Python is older, install a
newer Python and make it the `python3` on your `PATH`. Install any missing
tool. If `gh` is not logged in, run `gh auth login` and follow its questions.

## 2. Make a work folder and clone coo
```bash
mkdir -p "$HOME/coo-work/repos"
cd "$HOME/coo-work"
git clone https://github.com/karoliang/coo.git
cd coo
```
You should now be in `$HOME/coo-work/coo`. This guide assumes that folder. If
you already have a coo clone elsewhere, skip the `git clone` and `cd coo` lines
above, `cd` into your existing clone, and replace `$HOME/coo-work/coo` with its
path in every later command. If that clone already has a `coo.toml`, move it
aside before step 4; `coo-init` never overwrites one.

## 3. Create the practice repository on GitHub
```bash
cp -R examples/practice "$HOME/coo-work/repos/coo-practice"
cd "$HOME/coo-work/repos/coo-practice"
git init -b main
git config user.name "Your Name"
git config user.email "you@example.invalid"
git add .
git commit -m "Start practice project"
OWNER="$(gh api user --jq .login)"
gh repo create "$OWNER/coo-practice" --public --source . --remote origin --push
cd "$HOME/coo-work/coo"
```

Replace `Your Name` and `you@example.invalid` with your git name and email
before you run the block. You should see a push to a new repository. If
`coo-practice` is already used by your account, choose another name and use
it wherever this guide says `coo-practice`. If you cannot create a public
repository, remove `--public` and add `--private`; your plan must allow branch
protection on private repositories.

## 4. Write the coo config with coo-init
```bash
python3 tools/coo-init.py \
  --org "$OWNER" \
  --repos-root "$HOME/coo-work/repos" \
  --repos coo-practice \
  --test-command "python3 -m unittest" \
  --base-branch main \
  --agent-program claude \
  --max-workers 2
export COO_CONFIG="$HOME/coo-work/coo/coo.toml"
```
You should see `coo-init: wrote coo.toml` and a line that says the next command
is `python3 tools/coo-doctor.py`. If the command stops, read its error: it
names the answer to change. Fix that answer and run it again. The file is
never overwritten. To answer the questions one at a time, run
`python3 tools/coo-init.py` without options. For another agent, use
`--agent-program codex` or `--agent-program other`; with `other`, edit
`[lanes.commands]` in `coo.toml` as described in `docs/setup.md`.

## 5. Apply the coo labels
```bash
python3 tools/coo-labels.py --repo coo-practice --apply
```
You should see `coo-labels: applied 13 labels to <owner>/coo-practice`. If it
fails, check `gh auth status` and check that the repository name matches your
config.

## 6. Protect the main branch
```bash
gh api -X PUT "repos/$OWNER/coo-practice/branches/main/protection" --input - <<'JSON'
{"required_status_checks":{"strict":true,"contexts":["coo-check"]},"enforce_admins":true,"required_pull_request_reviews":null,"restrictions":null,"allow_force_pushes":false}
JSON
```
The command prints the branch protection that GitHub saved. It requires the
`coo-check` status and applies the rule to admins too. If GitHub returns a
branch protection error, check that your plan allows it for this repository,
or set the same rule by hand in the repository settings under Branches.

## 7. Schedule the two loops
```bash
CRON_DIR="$HOME/coo-work/coo"
( crontab -l 2>/dev/null || true
  printf '%s\n' \
    "*/10 * * * * cd '$CRON_DIR' && COO_CONFIG='$CRON_DIR/coo.toml' python3 tools/coo-autofill.py --repo coo-practice" \
    "*/5 * * * * cd '$CRON_DIR' && COO_CONFIG='$CRON_DIR/coo.toml' python3 tools/coo-pipeline.py --repo coo-practice"
) | crontab -
crontab -l
```
You should see your existing crontab lines, if any, followed by the two new
lines. They run autofill every 10 minutes and the pipeline every 5 minutes. If
`crontab` is not installed, install cron for your system and run the block
again. On macOS, if cron jobs do not run, allow the terminal or cron full disk
access in System Settings.

## 8. Run the doctor
```bash
python3 tools/coo-doctor.py
```
Every check line should begin with `OK`, and the last line should say
`0 need repair`. The doctor only reads your setup. If a line begins with
`FAIL`, read its `fix:` text, run the repair, and run the doctor again. Do not
continue until every line is `OK`.

## 9. Open the first ticket
```bash
gh issue create --repo "$OWNER/coo-practice" \
  --title "Add a farewell function" \
  --body-file examples/practice/tickets/02-add-farewell.md \
  --label ready-for-author --label coo-approved
```
You should see a link to issue `#1`. The two labels tell coo the ticket is
ready and trusted. If GitHub says a label does not exist, repeat step 5. If
the ticket already exists, use its number instead of `1` in the next steps.

## 10. Let an author work on the ticket
```bash
python3 tools/coo-autofill.py --repo coo-practice
while tools/coo-lane-reference.sh list | grep -q "coo-practice issue1"; do
  sleep 1
done
```
Autofill should print a line with `launch=[1]` and a line with
`#1 [author]: rc=0`. The loop waits until the author worker exits and prints
nothing when it is done. If no worker starts, run `python3 tools/coo-doctor.py`
again. If the worker stops without a pull request, read
`$HOME/.coo/state/coo-practice/work/issue1-author.out` and run autofill again.

## 11. Find the pull request
```bash
gh pr list --repo "$OWNER/coo-practice" --state open
```
You should see one open pull request, `#1`, with a title that mentions `#1`,
such as `Add a farewell function (#1)`. If you do not see one, read the worker output file
named in step 10, fix the cause, and run step 10 again.

## 12. Run the check and post the status
```bash
python3 tools/coo-check-post.py coo-practice 1
```
You should see `coo-check-post: coo-check success on <short sha>`. If the
command fails, read the output of the project tests, fix the pull request, and
run the command again.

## 13. Review the pull request
```bash
python3 tools/coo-review.py coo-practice 1
```
You should see `recorded review PASS <short sha>`. The reviewer reads the diff
at the exact pull request head and records a verdict. If you see a failure,
read the reviewer output named on screen, fix the pull request, and run step
12 and this step again.

## 14. Merge the pull request
```bash
HEAD="$(gh pr view 1 --repo "$OWNER/coo-practice" --json headRefOid -q .headRefOid)"
printf '%s\n' "$HEAD"
tools/coo-ship.sh coo-practice 1 "$HEAD" "first practice ticket"
```
The `printf` command prints the PR head SHA. The ship lines include
`allowed-files: ok`, `ci: green`, `ok: ok`, and `merged coo-practice#1 true`,
followed by the merge commit SHA that GitHub reports. The pull request merges
with squash and closes the ticket. If ship refuses, it prints the reason: read it, fix the cause, and
repeat the needed steps above. It never uses admin override.

## 15. Confirm the merge
```bash
gh pr view 1 --repo "$OWNER/coo-practice" --json state -q .state
```
You should see `MERGED`. If it says `OPEN`, read the output of step 14 and
repeat the repair.

## What next

You have completed one full loop: ticket, author, checks, review, merge.
`examples/practice/tickets/01-add-test-instructions.md` is a tier A ticket and
`examples/practice/tickets/03-must-be-refused.md` shows the refusal path.
Remove the two timer lines from your crontab when you want to stop the loops.
For every setting, see [the setup reference](setup.md). For how the parts fit
together, see [how coo works](how-coo-works.md).
