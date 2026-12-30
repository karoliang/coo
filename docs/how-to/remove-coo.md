# Remove coo completely

Removing coo means stopping its timers, then deleting the coo clone, the
state folder, and the local product clones you no longer want. It does not
delete anything on GitHub.

These commands delete files permanently. Check each path before you run the
block. The paths below are the ones from [getting started](../getting-started.md).
If you changed `site.repos_root` or `site.state_dir`, change the paths here
to match. If you added more repositories, add their clone folders to the
`rm -rf` line.

## 1. Stop the timers and workers

First pause coo and remove the timers as described in
[stop and pause](stop-and-pause.md). If you used launchd or systemd, remove
those units with the removal commands in
[run by itself](run-by-itself.md). Make sure no coo loop or worker is
running.

## 2. Delete the local files

Run this from a folder outside the coo clone. Remove the practice repository
line if you want to keep that practice clone.

```bash
(crontab -l 2>/dev/null || true) | { grep -v -e 'coo-autofill.py' -e 'coo-pipeline.py' || true; } | crontab -
rm -rf "$HOME/.coo"
rm -rf "$HOME/coo-work/coo"
rm -rf "$HOME/coo-work/repos/coo-practice"
```

The first line removes the two coo loop lines from your crontab and keeps
your other cron lines. The next lines remove the state folder (verdicts,
logs, mailbox, and lock files), the coo clone, and the practice copy. Your
other clones under `$HOME/coo-work/repos` are left alone.

## 3. What stays

- Your repositories and issues on GitHub stay until you delete them there.
- Your agent program and its login are separate from coo.
- Your product clones stay unless you remove them.
- Your mailbox notes in the state folder are deleted with `$HOME/.coo`.

After this, remove `COO_CONFIG` from your shell profile if you added it, and
close any terminal that exported it. There is no uninstall command in coo;
the steps on this page are the full removal.
