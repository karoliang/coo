#!/usr/bin/env python3
"""Tiny offline worker used only by the local smoke harness."""
import json
import os
import re
import subprocess
from pathlib import Path


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


def main():
    prompt = Path(os.environ["COO_PROMPT"]).read_text()
    out = Path(os.environ["COO_OUT"])
    lane, wt = os.environ["COO_LANE"], Path(os.environ["COO_WORKTREE"])
    if lane == "spec":
        tier = "C" if "tier-c-smoke" in prompt.lower() else "B"
        out.write_text(f"```\ntask_class: CAN\ntier: {tier}\nallowed_files: README.md\ncheck: python3 -m unittest\nexpect: smoke specification\nsplit: none\n```\n")
        return
    if lane.startswith("review") or lane == "security":
        out.write_text("verdict: PASS " + run("git", "-C", str(wt), "rev-parse", "HEAD") + "\n")
        return
    match = re.search(r"issue #(\d+)", prompt)
    number = match.group(1) if match else "1"
    target = wt / "README.md"
    target.write_text(target.read_text() + f"offline author result for issue {number}\n")
    run("git", "-C", str(wt), "add", str(target.relative_to(wt)))
    run("git", "-C", str(wt), "commit", "-m", f"smoke author issue {number}")
    run("git", "-C", str(wt), "push", "-u", "origin", run("git", "-C", str(wt), "branch", "--show-current"))
    sha = run("git", "-C", str(wt), "rev-parse", "HEAD")
    subprocess.run(["gh", "pr", "create", "--head", run("git", "-C", str(wt), "branch", "--show-current"), "--title", f"Smoke #{number}", "--body", f"Closes #{number}"], check=True, capture_output=True, text=True)
    state_path = Path(os.environ["COO_FAKE_GH_STATE"])
    state = json.loads(state_path.read_text())
    pr = next(reversed(state["prs"].values()))
    pr.update({"headRefOid": sha, "files": [{"path": "README.md"}], "changedFiles": 1})
    state_path.write_text(json.dumps(state, indent=2) + "\n")
    out.write_text(f"pushed {sha}; created PR for #{number}\n")


if __name__ == "__main__":
    main()
