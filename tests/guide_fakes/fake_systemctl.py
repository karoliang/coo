#!/usr/bin/env python3
"""Fake systemctl for how-to command tests."""
import sys

args = sys.argv[1:]
if not args or args[0] != "--user":
    print("fake systemctl: expected --user", file=sys.stderr)
    raise SystemExit(2)
command = args[1] if len(args) > 1 else ""
if command == "list-timers":
    print("coo-autofill.timer")
    print("coo-pipeline.timer")
    raise SystemExit(0)
if command in ("daemon-reload", "enable", "disable"):
    raise SystemExit(0)
print("fake systemctl: unsupported command", file=sys.stderr)
raise SystemExit(2)
