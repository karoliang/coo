# Add another repository

coo can work on more than one repository from the same coo clone and the
same config file. Each repository needs its own clone under `site.repos_root`
and its own name in `repos.names`.

## 1. Create the repository on GitHub

Create the repository on GitHub as you normally do. It can be empty or have
a main branch. You need write access to it.

## 2. Clone it beside the others

Run this from your coo clone. Replace `second-repo` with the repository
name, then run the block:

```bash
OWNER="$(gh api user --jq .login)"
REPO=second-repo
cd "$HOME/coo-work/repos"
git clone "https://github.com/$OWNER/$REPO.git"
git -C "$REPO" config user.name "Your Name"
git -C "$REPO" config user.email "you@example.invalid"
cd "$HOME/coo-work/coo"
```

Replace `Your Name` and `you@example.invalid` with your git name and email.
The clone folder name must match the repository name exactly.

## 3. Add the name to coo.toml

Open `$HOME/coo-work/coo/coo.toml` in an editor. Find `[repos]` and add the
new name to `names`. For example:

```toml
[repos]
names = ["coo-practice", "second-repo"]
check_command = "python3 -m unittest"
```

`check_command` under `[repos]` applies to every repository. Set it to a
command that works in each clone, for example a script with the same name in
both repositories. See the [setup reference](../setup.md#repos) for the keys.

If the repository needs different limits, add a table named after it under
`[repos.caps]`:

```toml
[repos.caps.second-repo]
author_live = 1
author_per_run = 1
```

## 4. Repeat the label and protection steps

In [getting started](../getting-started.md), repeat section 5 with
`--repo second-repo` to apply the labels, and section 6 with the new
repository name to protect main. The required check name must match
`checks.required_fallback` in `coo.toml`.

## 5. Run the doctor

```bash
python3 tools/coo-doctor.py
```

Every repository gets its own rights, clone, branch, labels, and protection
lines. Fix each `FAIL` line with the `fix:` text and run the doctor again.
The timers in getting started pass `--repo coo-practice`; add a matching pair
of timer lines for each extra repository. See
[run by itself](run-by-itself.md) for the timer options.
