# Run coo by itself

The two loops are `coo-autofill.py` and `coo-pipeline.py`. They make no model
calls until they start a worker. Run them from a timer on the machine that
has your clones, your `coo.toml`, and your agent login.

Pick one timer method for your system. Do not enable two methods for the
same loop at the same time.

## Cron on macOS or Linux

Follow section 7 of [getting started](../getting-started.md#7-schedule-the-two-loops).
It adds the two lines to your user crontab.

## launchd on macOS

This writes two user agents under `$HOME/Library/LaunchAgents`. They run
every 10 minutes and every 5 minutes. Change `StartInterval` if you want
another interval; it is in seconds.

```bash
mkdir -p "$HOME/.coo/state/logs" "$HOME/Library/LaunchAgents"
cat > "$HOME/Library/LaunchAgents/com.example.coo-autofill.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.example.coo-autofill</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>-lc</string>
    <string>cd "$HOME/coo-work/coo" &amp;&amp; export COO_CONFIG="$HOME/coo-work/coo/coo.toml" &amp;&amp; exec python3 tools/coo-autofill.py --repo coo-practice</string>
  </array>
  <key>StartInterval</key><integer>600</integer>
  <key>RunAtLoad</key><false/>
  <key>StandardOutPath</key><string>/tmp/coo-autofill.log</string>
  <key>StandardErrorPath</key><string>/tmp/coo-autofill.err</string>
</dict>
</plist>
PLIST
cat > "$HOME/Library/LaunchAgents/com.example.coo-pipeline.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.example.coo-pipeline</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>-lc</string>
    <string>cd "$HOME/coo-work/coo" &amp;&amp; export COO_CONFIG="$HOME/coo-work/coo/coo.toml" &amp;&amp; exec python3 tools/coo-pipeline.py --repo coo-practice</string>
  </array>
  <key>StartInterval</key><integer>300</integer>
  <key>RunAtLoad</key><false/>
  <key>StandardOutPath</key><string>/tmp/coo-pipeline.log</string>
  <key>StandardErrorPath</key><string>/tmp/coo-pipeline.err</string>
</dict>
</plist>
PLIST
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.example.coo-autofill.plist"
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.example.coo-pipeline.plist"
launchctl list | grep com.example.coo
```

The last command lists the two loaded agents. To remove them, run:

```bash
launchctl bootout "gui/$(id -u)/com.example.coo-autofill" 2>/dev/null || true
launchctl bootout "gui/$(id -u)/com.example.coo-pipeline" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/com.example.coo-autofill.plist" \
  "$HOME/Library/LaunchAgents/com.example.coo-pipeline.plist"
```

## systemd on Linux

This writes user units under `$HOME/.config/systemd/user`. The timers start
after two minutes and then run at the chosen interval.

```bash
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/coo-autofill.service" <<'UNIT'
[Unit]
Description=coo autofill loop
[Service]
Type=oneshot
ExecStart=/bin/bash -lc 'cd "%h/coo-work/coo" && export COO_CONFIG="%h/coo-work/coo/coo.toml" && exec python3 tools/coo-autofill.py --repo coo-practice'
UNIT
cat > "$HOME/.config/systemd/user/coo-autofill.timer" <<'UNIT'
[Unit]
Description=Run coo autofill
[Timer]
OnBootSec=2min
OnUnitActiveSec=10min
Unit=coo-autofill.service
[Install]
WantedBy=timers.target
UNIT
cat > "$HOME/.config/systemd/user/coo-pipeline.service" <<'UNIT'
[Unit]
Description=coo pipeline loop
[Service]
Type=oneshot
ExecStart=/bin/bash -lc 'cd "%h/coo-work/coo" && export COO_CONFIG="%h/coo-work/coo/coo.toml" && exec python3 tools/coo-pipeline.py --repo coo-practice'
UNIT
cat > "$HOME/.config/systemd/user/coo-pipeline.timer" <<'UNIT'
[Unit]
Description=Run coo pipeline
[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
Unit=coo-pipeline.service
[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now coo-autofill.timer coo-pipeline.timer
systemctl --user list-timers 'coo-*'
```

To remove them, run:

```bash
systemctl --user disable --now coo-autofill.timer coo-pipeline.timer
rm -f "$HOME/.config/systemd/user/coo-autofill.service" \
  "$HOME/.config/systemd/user/coo-autofill.timer" \
  "$HOME/.config/systemd/user/coo-pipeline.service" \
  "$HOME/.config/systemd/user/coo-pipeline.timer"
systemctl --user daemon-reload
```

## Check the timers

`python3 tools/coo-doctor.py` accepts the two loops as cron lines, launchd
plists under `$HOME/Library/LaunchAgents`, or systemd user services with
matching timer units enabled under `timers.target.wants`. After a timer
change, run the doctor and run one loop by hand once. Logs for the launchd agents are in `/tmp/coo-autofill.log` and
`/tmp/coo-pipeline.log` when that file is configured. To stop loops, see
[stop and pause](stop-and-pause.md).
