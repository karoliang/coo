# Set limits and keep costs down

coo does not include a model and does not know your provider's prices. Each
time a loop starts a worker, your agent program runs and may use your quota
or bill. coo limits how many workers the loops start and how often the
timers run. It cannot see your provider account or stop a worker you start
by hand.

## Limit workers in coo.toml

The caps live under `[repos.caps.default]` for all repositories. A table
named after one repository overrides them for that repository.

```toml
[repos.caps.default]
author_live = 2
author_per_run = 2
sensitive_live = 1
spec_per_run = 2
spec_live = 2
rework_per_run = 1

[repos.caps.coo-practice]
author_live = 1
author_per_run = 1
```

- `author_live` and `author_per_run` limit running and new author workers.
- `sensitive_live` limits workers for sensitive or tier C work.
- `spec_per_run` and `spec_live` limit spec writers.
- `rework_per_run` limits rework launches in one pipeline pass.

Lower these numbers to reduce agent starts. Raise them only when your account
and review capacity can handle the work. `coo-init.py` writes starting values
based on the number you give for workers at once.

## Slow the timers

The getting-started cron lines run autofill every 10 minutes and the pipeline
every 5 minutes. Edit the schedule in `crontab -e`, or change the intervals
in the launchd or systemd units described in
[run by itself](run-by-itself.md). Check the lines with:

```bash
crontab -l | grep -E 'coo-autofill.py|coo-pipeline.py'
```

Fewer timer runs mean fewer chances to start a worker. They also mean new
tickets wait longer. Choose a timer interval that fits your review time.

## Keep the clone and disk small

The tidy settings control cleanup of old worktrees, branches, logs, and
state files. `tools/coo-tidy.sh`, `tools/coo-reap.py`, and `tools/coo-clean.py`
are dry-run until you add `--apply`. Run a dry run first and read its output.
The doctor warns when free disk falls below `tidy.disk_soft_gb` and fails
below 1 GB.

## Check before you leave it running

Run `python3 tools/coo-doctor.py` after changing caps or timers. Then start
one ticket and watch it. Do not leave loops running while you are still
testing a new agent command.
