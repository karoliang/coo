#!/usr/bin/env python3
"""Run the full coo loop offline in a throwaway folder.

Usage:
  python3 tools/coo-demo.py
  python3 tools/coo-demo.py --bad-change

The demo uses the fake GitHub in tests/smoke and a pretend worker that makes a
real small change in a temporary git repository. It needs no network, no model
and no account. Everything it creates is inside one temporary folder, removed
when the run ends.
"""
import argparse
import json
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
FAKE_GH = ROOT / "tests" / "smoke" / "fake_gh.py"

BASE_APP = '''def greet(name):
    return f"Hello, {name}!"
'''
TEST_APP = '''import unittest
from app import greet


class GreetTest(unittest.TestCase):
    def test_greet(self):
        self.assertEqual(greet("Ada"), "Hello, Ada!")


if __name__ == "__main__":
    unittest.main()
'''
GOOD_APP = BASE_APP + '''

def farewell(name):
    return f"Goodbye, {name}!"
'''
BAD_APP = '''def greet(name):
    return f"Goodbye, {name}!"
'''
TICKET_BODY = '''```
task_class: CAN
tier: B
allowed_files: app.py
check: python3 -m unittest
expect: all tests pass
split: none
```'''


class DemoError(RuntimeError):
    pass


def run(argv, env, cwd=ROOT, check=True):
    result = subprocess.run(
        [str(item) for item in argv],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = (result.stdout + result.stderr).strip()
        raise DemoError(f"command failed ({result.returncode}): {' '.join(str(x) for x in argv)}\n{detail}")
    return result


def write_config(path, root, repos, state_dir, worker_command):
    text = f'''[site]
org = "example-org"
repos_root = "{repos}"
state_dir = "{state_dir}"
mailbox_root = "{root / "mailbox"}"
verdicts_file = "{root / "verdicts.jsonl"}"
decisions_log = "{root / "decisions.md"}"
kill_switch = "{root / "disabled"}"

[repos]
names = ["practice"]

[repos.caps.default]
author_live = 4
author_per_run = 4
sensitive_live = 2
spec_per_run = 4
spec_live = 4
rework_per_run = 2

[lanes]
spawn_cmd = "tools/coo-lane-reference.sh spawn"
list_cmd = "tools/coo-lane-reference.sh list"
author_lane = "author"
author_lane_big = "author-big"
reviewer_lane = "reviewer"
spec_lane = "spec"
seat_review_lanes = ["reviewer"]
security_lanes = ["security"]

[lanes.commands]
author = "{worker_command}"
author-big = "{worker_command}"
spec = "{worker_command}"
reviewer = "{worker_command}"
security = "{worker_command}"

[merge]
method = "squash"
base_branch = "main"
seat_merge = true

[security]
trusted_associations = ["OWNER", "MEMBER", "COLLABORATOR"]
trusted_label = "coo-approved"

[checks]
required_fallback = ["build", "test"]
fail_age_minutes = 0

[gates]
loosening_regex = "(baseline|allowlist|codeowners|\\\\.github/)"

[tidy]
worktree_min_idle_hours = 0
max_worktrees_per_run = 20
worktree_dir = ".worktrees"
'''
    path.write_text(text)


def write_fake_gh(bin_dir, state_file):
    gh = bin_dir / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        f"export COO_FAKE_GH_STATE={shlex.quote(str(state_file))}\n"
        f"exec {shlex.quote(sys.executable)} {shlex.quote(str(FAKE_GH))} \"$@\"\n"
    )
    gh.chmod(0o755)
    python3_link = bin_dir / "python3"
    try:
        python3_link.symlink_to(sys.executable)
    except OSError:
        pass


def base_env(root, bin_dir, config_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith("COO_")}
    env["COO_CONFIG"] = str(config_path)
    env["COO_FAKE_GH_STATE"] = str(root / "gh.json")
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def setup_fixture(root, config_path, worker_command):
    repos = root / "repos"
    state_dir = root / "state"
    repos.mkdir()
    state_dir.mkdir()
    bin_dir = root / "bin"
    bin_dir.mkdir()
    state_file = root / "gh.json"
    write_fake_gh(bin_dir, state_file)
    write_config(config_path, root, repos, state_dir, worker_command)

    remote = root / "remote.git"
    git("init", "--bare", str(remote), cwd=root)
    repo = repos / "practice"
    git("clone", str(remote), str(repo), cwd=root)
    git("checkout", "-b", "main", cwd=repo)
    git("config", "user.name", "Demo User", cwd=repo)
    git("config", "user.email", "demo@example.invalid", cwd=repo)
    git("config", "commit.gpgsign", "false", cwd=repo)
    (repo / "app.py").write_text(BASE_APP)
    (repo / "test_app.py").write_text(TEST_APP)
    git("add", "app.py", "test_app.py", cwd=repo)
    git("commit", "-m", "base project", cwd=repo)
    git("push", "-u", "origin", "main", cwd=repo)

    issue = {
        "number": 1,
        "title": "Add a farewell function",
        "body": TICKET_BODY,
        "author_association": "OWNER",
        "labels": [{"name": "ready-for-author"}],
    }
    state = {
        "issues": [issue],
        "issues_by_number": {},
        "prs": {},
        "mutations": [],
        "calls": [],
        "protection": {"required_status_checks": {"contexts": ["build", "test"]}},
    }
    state_file.write_text(json.dumps(state, indent=2) + "\n")
    return {"repos": repos, "state_dir": state_dir, "bin_dir": bin_dir, "state_file": state_file,
            "remote": remote, "repo": repo}


def git(*args, cwd):
    result = subprocess.run(["git", *map(str, args)], cwd=str(cwd), capture_output=True, text=True)
    if result.returncode != 0:
        raise DemoError(f"git {' '.join(map(str, args))} failed\n{result.stderr.strip()}")
    return result.stdout.strip()


def wait_for_author(env, tag, deadline=20):
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        result = run(["bash", ROOT / "tools" / "coo-lane-reference.sh", "list"], env, check=False)
        if tag not in result.stdout:
            return
        time.sleep(0.05)
    raise DemoError("the pretend author did not finish in time")


def read_state(state_file):
    return json.loads(state_file.read_text())


def save_state(state_file, state):
    state_file.write_text(json.dumps(state, indent=2) + "\n")


def worker_main():
    lane = os.environ.get("COO_LANE", "")
    out = pathlib.Path(os.environ["COO_OUT"])
    worktree = pathlib.Path(os.environ["COO_WORKTREE"])
    if lane == "reviewer":
        head = git("rev-parse", "HEAD", cwd=worktree)
        diff = subprocess.run(["git", "-C", str(worktree), "diff", "origin/main...HEAD"], capture_output=True, text=True).stdout
        verdict = "PASS" if "def farewell" in diff else "FAIL"
        out.write_text(f"verdict: {verdict} {head}\n")
        return 0
    prompt = pathlib.Path(os.environ["COO_PROMPT"]).read_text()
    marker = "issue #"
    number = "1"
    if marker in prompt:
        number = prompt.split(marker, 1)[1].split(":", 1)[0].strip()
    bad = "--bad" in sys.argv
    target = worktree / "app.py"
    target.write_text(BAD_APP if bad else GOOD_APP)
    subprocess.run(["git", "-C", str(worktree), "add", "app.py"], check=True)
    subprocess.run(["git", "-C", str(worktree), "commit", "-m", f"demo change for issue #{number}"], check=True, capture_output=True, text=True)
    branch = git("branch", "--show-current", cwd=worktree)
    subprocess.run(["git", "-C", str(worktree), "push", "-u", "origin", branch], check=True, capture_output=True, text=True)
    subprocess.run(["gh", "pr", "create", "--head", branch, "--title", "Demo change", "--body", f"Closes #{number}"], cwd=str(worktree), check=True, capture_output=True, text=True)
    out.write_text("made the change and opened a pull request\n")
    return 0


def show_result(diff, gate_lines):
    print("\nChange:")
    print(diff.rstrip())
    print("\nGates checked:")
    for line in gate_lines:
        print(f"- {line}")


def demo(bad_change):
    with tempfile.TemporaryDirectory(prefix="coo-demo-") as tmp:
        root = pathlib.Path(tmp)
        config_path = root / "coo.toml"
        worker_command = f"{shlex.quote(sys.executable)} {shlex.quote(str(ROOT / 'tools' / 'coo-demo.py'))} --worker" + (" --bad" if bad_change else "")
        fixture = setup_fixture(root, config_path, worker_command)
        env = base_env(root, fixture["bin_dir"], config_path)

        print("coo demo: an offline run in a temporary folder. No account, network, model or cost.")

        print("1. Ticket: opened ticket #1 asking for a small change to app.py.")
        state_file = fixture["state_file"]
        worktree = fixture["repos"] / "practice" / ".worktrees" / "issue1-author"

        author = run([sys.executable, TOOLS / "coo-autofill.py", "--repo", "practice"], env, check=False)
        if author.returncode != 0:
            raise DemoError(f"author step failed\n{(author.stdout + author.stderr).strip()}")
        wait_for_author(env, "issue1")
        state = read_state(state_file)
        if not state.get("prs"):
            output_file = fixture["state_dir"] / "practice" / "work" / "issue1-author.out"
            detail = output_file.read_text() if output_file.is_file() else ""
            raise DemoError(f"the pretend author opened no pull request\n{detail}")

        pr = next(iter(state["prs"].values()))
        number = pr["number"]
        sha = git("rev-parse", "HEAD", cwd=worktree)
        changed = [line for line in git("diff", "--name-only", "origin/main...HEAD", cwd=worktree).splitlines() if line]
        pr["headRefOid"] = sha
        pr["files"] = [{"path": path} for path in changed]
        pr["changedFiles"] = len(changed)
        pr["headRepo"] = "example-org/practice"
        pr["baseRefName"] = "main"
        save_state(state_file, state)
        git("--git-dir", str(fixture["remote"]), "update-ref", f"refs/pull/{number}/head", sha, cwd=root)
        diff = git("diff", "origin/main...HEAD", cwd=worktree)
        print(f"2. Author: a pretend worker changed {', '.join(changed)} in its own worktree and opened pull request #{number}.")

        check = subprocess.run(["bash", "-c", "python3 -m unittest"], cwd=str(worktree), env=env, capture_output=True, text=True)
        green = check.returncode == 0
        state = read_state(state_file)
        pr = state["prs"][str(number)]
        conclusion = "SUCCESS" if green else "FAILURE"
        pr["statusCheckRollup"] = [
            {"name": "build", "conclusion": conclusion},
            {"name": "test", "conclusion": conclusion},
        ]
        save_state(state_file, state)
        ci = run([sys.executable, TOOLS / "coo-ci.py", "practice", str(number)], env, check=False)
        if green:
            if ci.returncode != 0:
                raise DemoError(f"checks should be green\n{(ci.stdout + ci.stderr).strip()}")
            print("3. Checks: ran python3 -m unittest; it passed and the required checks are green.")
        else:
            if ci.returncode == 0:
                raise DemoError("checks should be red for a bad change")
            print("3. Checks: ran python3 -m unittest; it failed, so the required checks are red.")
            allowed = run([sys.executable, TOOLS / "coo-allowed-files.py", "practice", str(number)], env, check=False)
            if allowed.returncode != 0:
                raise DemoError(f"allowed_files should still pass\n{(allowed.stdout + allowed.stderr).strip()}")
            refused = run(["bash", TOOLS / "coo-ship.sh", "practice", str(number), sha, "demo merge"], {**env, "COO_SEAT": "1"}, check=False)
            if refused.returncode == 0 or "required CI is not green" not in (refused.stdout + refused.stderr):
                raise DemoError(f"the bad change should be refused by coo-ship\n{(refused.stdout + refused.stderr).strip()}")
            print(f"Refused: coo-ship did not merge pull request #{number} because the required checks are not green.")
            show_result(diff, [
                f"ticket spec allowed_files: {', '.join(changed)}",
                "required checks: not green (python3 -m unittest failed)",
                "merge: refused by coo-ship",
            ])
            return 0

        review = run([sys.executable, TOOLS / "coo-review.py", "practice", str(number)], env, check=False)
        if review.returncode != 0:
            raise DemoError(f"review step failed\n{(review.stdout + review.stderr).strip()}")
        print(f"4. Review: a second pretend worker read the change at commit {sha[:8]} and recorded a PASS verdict.")

        merged = run(["bash", TOOLS / "coo-ship.sh", "practice", str(number), sha, "demo merge"], {**env, "COO_SEAT": "1"}, check=False)
        if merged.returncode != 0:
            raise DemoError(f"merge step failed\n{(merged.stdout + merged.stderr).strip()}")
        state = read_state(state_file)
        if not state["prs"][str(number)].get("merged"):
            raise DemoError("coo-ship reported success but the fake GitHub did not record a merge")
        tier = run([sys.executable, TOOLS / "tier.py", "app.py"], env).stdout.splitlines()[0].strip()
        print(f"5. Merge: coo-ship checked the ticket, changed files, checks, and review, then merged pull request #{number}.")
        show_result(diff, [
            f"exact head commit: {sha}",
            f"ticket spec allowed_files: {', '.join(changed)}",
            "required checks: build, test green",
            "review: PASS at the exact head from a reviewer other than the author",
            f"tier: {tier}",
            "merge: squash into main",
        ])
        return 0


def main():
    if "--worker" in sys.argv[1:]:
        try:
            return worker_main()
        except Exception as exc:
            print(f"demo worker failed: {exc}", file=sys.stderr)
            return 1
    parser = argparse.ArgumentParser(description="Run the coo loop offline in a throwaway folder.")
    parser.add_argument("--bad-change", action="store_true", help="show a change that breaks a check and is refused")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        found = f"{sys.version_info[0]}.{sys.version_info[1]}"
        print(f"coo demo needs Python 3.11 or newer; found {found}.", file=sys.stderr)
        print("Install Python 3.11 or newer and make sure python3 --version shows it, then run this command again.", file=sys.stderr)
        return 1
    try:
        return demo(args.bad_change)
    except DemoError as exc:
        print(f"demo failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
