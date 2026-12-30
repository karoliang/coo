#!/usr/bin/env python3
"""Fake crontab for the getting-started guide test."""
import os
import pathlib
import sys

path = pathlib.Path(os.environ["GETTING_STARTED_CRONTAB"])
args = sys.argv[1:]
if args == ["-l"]:
    if not path.exists():
        print("no crontab for user", file=sys.stderr)
        raise SystemExit(1)
    sys.stdout.write(path.read_text(encoding="utf-8"))
    raise SystemExit(0)
if args == ["-"]:
    path.write_text(sys.stdin.read(), encoding="utf-8")
    raise SystemExit(0)
print("fake crontab: unsupported arguments", file=sys.stderr)
raise SystemExit(2)
