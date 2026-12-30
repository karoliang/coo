# Stop and pause everything

There are two kinds of stop. Pause asks coo not to change anything. Stop
also removes the timers so the loops do not start again.

## Pause

Create the kill switch file. While it exists, these tools print
`STANDING DOWN` and stop: autofill, pipeline, ship, review, verdict, mail,
the launch ledger write commands, clean, reap, tidy, and labels with `--apply`. These do not check
the switch: `coo-init`, `coo-check-post`, `coo-apply-guard` and
`coo-lane-reference.sh`. Read-only commands and dry runs still work.

```bash
mkdir -p "$HOME/.coo/state"
touch "$HOME/.coo/state/disabled"
```

The default path is `$HOME/.coo/state/disabled`. If `coo.toml` sets another
`site.state_dir` or `site.kill_switch`, create that file instead.

A running agent session is not stopped by this file. A timer may still run
and print `STANDING DOWN`. It will not start new workers or merge.

Remove the file to resume:

```bash
rm -f "$HOME/.coo/state/disabled"
```

## Stop the timers

This removes the two coo loop lines from your crontab and leaves your other
cron lines alone. Check the output of the last command.

```bash
(crontab -l 2>/dev/null || true) | { grep -v -e 'coo-autofill.py' -e 'coo-pipeline.py' || true; } | crontab -
crontab -l
```

If you used launchd or systemd, remove those units with the commands in
[run by itself](run-by-itself.md). Adding the cron lines back is section 7
of [getting started](../getting-started.md#7-schedule-the-two-loops).

## Stop a running worker

`tools/coo-lane-reference.sh list` prints live lanes. Stop the agent process
with your normal process control if you need to end it now. A lane that was
interrupted can leave a worktree or branch; use the tidy tools in
[docs/tidy.md](../tidy.md) later. Do not delete a worktree that another
process is still using.

To stop everything at once, pause first, remove the timers, then stop any
live agent processes. To resume, remove the kill switch file, add the timers
again, and run `python3 tools/coo-doctor.py`.
