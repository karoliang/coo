#!/usr/bin/env python3
"""Fake launchctl for how-to command tests."""
import sys

args = sys.argv[1:]
if not args:
    raise SystemExit(2)
if args[0] == "list":
    print("123\t0\tcom.example.coo-autofill")
    print("124\t0\tcom.example.coo-pipeline")
    raise SystemExit(0)
if args[0] in ("bootstrap", "bootout"):
    raise SystemExit(0)
print("fake launchctl: unsupported arguments", file=sys.stderr)
raise SystemExit(2)
