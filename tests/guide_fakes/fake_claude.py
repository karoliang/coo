#!/usr/bin/env python3
"""Fake agent for the getting-started guide test: one author edit and a pass verdict."""
import os
import pathlib
import subprocess
import sys


def run(argv, cwd=None, check=True):
    return subprocess.run(argv, cwd=cwd, text=True, capture_output=True, check=check)


if "--version" in sys.argv:
    print("claude 0.0-fake")
    raise SystemExit(0)

lane = os.environ.get("COO_LANE", "")
worktree = pathlib.Path(os.environ.get("COO_WORKTREE") or os.getcwd())

if lane == "reviewer":
    head = run(["git", "rev-parse", "HEAD"], cwd=worktree).stdout.strip()
    text = f"Reviewed the practice diff.\n\nVERDICT: PASS {head}\n"
    out = os.environ.get("COO_OUT")
    if out:
        pathlib.Path(out).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    raise SystemExit(0)

if lane in ("author", "author-big"):
    greeting = worktree / "greeting.py"
    test_file = worktree / "test_greeting.py"
    text = greeting.read_text(encoding="utf-8")
    if "def farewell" not in text:
        text = text.rstrip() + '\n\n\ndef farewell(name):\n    return f"Goodbye, {name}!"\n'
        greeting.write_text(text, encoding="utf-8")
    test_text = test_file.read_text(encoding="utf-8")
    if "farewell" not in test_text:
        test_text = test_text.replace("from greeting import greet", "from greeting import farewell, greet")
        marker = 'if __name__ == "__main__":'
        addition = (
            "\nclass FarewellTests(unittest.TestCase):\n"
            "    def test_farewell(self):\n"
            "        self.assertEqual(farewell(\"Ada\"), \"Goodbye, Ada!\")\n\n\n"
        )
        if marker in test_text:
            test_text = test_text.replace(marker, addition + marker, 1)
        else:
            test_text += addition
        test_file.write_text(test_text, encoding="utf-8")
    run(["git", "add", "greeting.py", "test_greeting.py"], cwd=worktree)
    run(["git", "commit", "-m", "Add farewell function"], cwd=worktree)
    run(["git", "push", "origin", "HEAD"], cwd=worktree)
    branch = run(["git", "branch", "--show-current"], cwd=worktree).stdout.strip()
    created = run(
        ["gh", "pr", "create", "--head", branch, "--base", "main",
         "--title", "Add a farewell function (#1)",
         "--body", "Closes #1\n\nAdds farewell and a test."],
        cwd=worktree,
    )
    print(f"author: opened {created.stdout.strip()}")
    raise SystemExit(0)

print(f"fake claude: unsupported lane {lane!r}", file=sys.stderr)
raise SystemExit(1)
