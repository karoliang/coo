#!/usr/bin/env python3
"""Fake other agent for how-to command tests."""
import pathlib
import sys

if "--prompt-file" in sys.argv:
    prompt = sys.argv[sys.argv.index("--prompt-file") + 1]
    pathlib.Path(prompt).read_text(encoding="utf-8")
    print("OK")
    raise SystemExit(0)
print("fake your-agent: unsupported arguments", file=sys.stderr)
raise SystemExit(2)
