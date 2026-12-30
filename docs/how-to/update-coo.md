# Update coo

Update coo from its public repository, then check your setup again. Your
`coo.toml`, your product clones, and your state files are not changed by the
update itself. New releases can add labels or settings; the doctor and the
release notes tell you when to act.

Run these commands in your coo clone:

```bash
cd "$HOME/coo-work/coo"
git status --short
git pull --ff-only
```

If `git status --short` prints lines, you have local changes. Save them or
ask before updating; `git pull --ff-only` will stop rather than mix them.
The update command never rewrites your commits and never force-pushes.

Read the top of `CHANGELOG.md` for what changed. Then run the doctor:

```bash
python3 tools/coo-doctor.py
```

Fix every `FAIL` line with its `fix:` text. If the release added a new
standard label, run the labels command again:

```bash
python3 tools/coo-labels.py --repo coo-practice --apply
```

If the release changed a setup step, compare your file with
[the setup reference](../setup.md) and edit only the keys named in the
release notes. `python3 tools/coo-init.py` never overwrites an existing
`coo.toml`, so keep your file.

Timers point to the same clone and config, so they pick up the updated
files on their next run. Run `python3 tools/coo-doctor.py` once more after
any timer or label change.
