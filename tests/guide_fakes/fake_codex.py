#!/usr/bin/env python3
"""Fake codex for how-to command tests."""
import os
import pathlib
import sys


if "--version" in sys.argv:
    print("codex-cli 0.0-fake")
    raise SystemExit(0)
if "exec" in sys.argv:
    sys.stdin.read()
    result = "OK\n"
    out = os.environ.get("COO_OUT")
    if out:
        pathlib.Path(out).write_text(result, encoding="utf-8")
    sys.stdout.write(result)
    raise SystemExit(0)
print("fake codex: unsupported arguments", file=sys.stderr)
raise SystemExit(2)
