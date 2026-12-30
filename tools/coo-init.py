#!/usr/bin/env python3
"""Ask seven questions, check the answers, and write a new coo.toml.

Every question also has a command-line option so scripts can answer all seven
without prompts. An existing output file is never overwritten.
"""
import argparse
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys

if sys.version_info < (3, 11):
    sys.exit(f"coo-init needs Python 3.11 or newer; found {sys.version_info[0]}.{sys.version_info[1]}")

import tomllib

OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


class InitError(RuntimeError):
    pass


def expand_path(value):
    return pathlib.Path(os.path.expanduser(str(value))).resolve()


def check_owner(value):
    value = value.strip()
    if not OWNER_RE.fullmatch(value):
        raise ValueError("use a GitHub org or user name with letters, digits and single hyphens")
    return value


def check_repos_root(value):
    path = expand_path(value)
    if not path.is_dir():
        raise ValueError(f"folder does not exist: {path}")
    return str(path)


def check_repos(value):
    names = [part.strip() for part in value.replace(" ", ",").split(",") if part.strip()]
    if not names:
        raise ValueError("give at least one repository name")
    for name in names:
        if not REPO_RE.fullmatch(name) or name in (".", ".."):
            raise ValueError(f"bad repository name: {name}")
    if len(set(names)) != len(names):
        raise ValueError("repository names must not repeat")
    return names


def check_test_command(value):
    value = value.strip()
    if not value:
        raise ValueError("give the command that runs the project tests")
    try:
        words = shlex.split(value)
    except ValueError as exc:
        raise ValueError(f"shell quoting problem: {exc}") from exc
    words = [word for word in words if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word)]
    if not words:
        raise ValueError("give the command that runs the project tests")
    first = words[0]
    if "/" in first or first.startswith("."):
        if not pathlib.Path(first).is_file():
            raise ValueError(f"command file not found: {first}")
    elif shutil.which(first) is None:
        raise ValueError(f"command not found on PATH: {first}")
    return value


def check_base_branch(value):
    value = value.strip()
    if not value or value.startswith("-"):
        raise ValueError("give a branch name such as main")
    try:
        result = subprocess.run(
            ["git", "check-ref-format", "--branch", value],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise ValueError("git is not installed or not on PATH") from exc
    if result.returncode != 0:
        raise ValueError(f"not a valid git branch name: {value}")
    return value


def check_agent(value):
    value = value.strip().lower()
    if value not in ("claude", "codex", "other"):
        raise ValueError("choose claude, codex or other")
    if value in ("claude", "codex") and shutil.which(value) is None:
        raise ValueError(f"{value} was not found on PATH; install it or choose other")
    return value


def check_max_workers(value):
    try:
        number = int(str(value).strip())
    except ValueError as exc:
        raise ValueError("use a whole number from 1 to 50") from exc
    if not 1 <= number <= 50:
        raise ValueError("use a whole number from 1 to 50")
    return number


def check_clones(repos_root, repos):
    missing = []
    for name in repos:
        clone = pathlib.Path(repos_root) / name
        if not (clone.is_dir() and (clone / ".git").exists()):
            missing.append(str(clone))
    if missing:
        raise ValueError("clone missing (clone the repository there first): " + ", ".join(missing))


def agent_command(agent):
    if agent == "claude":
        return 'claude -p --dangerously-skip-permissions "$(cat "$COO_PROMPT")"'
    if agent == "codex":
        return 'codex exec --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check -C "$COO_WORKTREE" - < "$COO_PROMPT"'
    return 'your-agent-command --prompt-file "$COO_PROMPT"'


def toml_text(value):
    return json.dumps(str(value), ensure_ascii=False)


def config_text(answers):
    owner = answers["org"]
    root = answers["repos_root"]
    repos = answers["repos"]
    command = answers["test_command"]
    branch = answers["base_branch"]
    agent = answers["agent_program"]
    workers = answers["max_workers"]
    lane_cmd = agent_command(agent)
    per_run = min(workers, 3)
    sensitive = max(1, min(workers, 2))
    names = ", ".join(toml_text(name) for name in repos)
    state_dir = "$HOME/.coo/state"
    return f'''# coo.toml written by coo-init.py.
# Keep this file private. Every setting is explained in docs/setup.md.

[site]
org = {toml_text(owner)}
repos_root = {toml_text(root)}
state_dir = {toml_text(state_dir)}

[repos]
names = [{names}]
check_command = {toml_text(command)}

[repos.caps.default]
author_live = {workers}
author_per_run = {per_run}
sensitive_live = {sensitive}
spec_per_run = {per_run}
spec_live = {workers}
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
author = {toml_text(lane_cmd)}
author-big = {toml_text(lane_cmd)}
reviewer = {toml_text(lane_cmd)}
spec = {toml_text(lane_cmd)}
security = {toml_text(lane_cmd)}

[merge]
method = "squash"
base_branch = {toml_text(branch)}
never_admin = true
seat_merge = false

[security]
trusted_associations = ["OWNER", "MEMBER", "COLLABORATOR"]
trusted_label = "coo-approved"

[tidy]
worktree_dir = ".worktrees"
worktree_min_idle_hours = 6
max_worktrees_per_run = 20
max_branches_per_run = 50
stale_lane_minutes = 45
work_days = 14
tmp_hours = 24
max_deletions_per_run = 500
log_max_mb = 5
log_archives = 14
mailbox_archive_hours = 720
disk_soft_gb = 10
disk_hard_gb = 3
cto_seat = "cto"

[checks]
required_fallback = ["coo-check"]
advisory_suffix = "[advisory]"
fail_age_minutes = 30

[gates]
loosening_regex = "(baseline|allowlist|allow-list|ratchet|codeowners|\\\\.github/|eslint|tsconfig|lefthook|husky|semgrep|ignore)"
'''


def ask(value, label, default, check):
    if value is not None:
        try:
            return check(value)
        except ValueError as exc:
            raise InitError(f"{label}: {exc}") from exc
    while True:
        shown = f" [{default}]" if default else ""
        try:
            raw = input(f"{label}{shown}: ").strip()
        except EOFError as exc:
            raise InitError(f"missing answer for {label}; pass its command-line option") from exc
        if not raw and default:
            raw = default
        try:
            return check(raw)
        except ValueError as exc:
            print(f"  {exc}; try again")


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Ask seven questions and write a new coo.toml.")
    parser.add_argument("--org", help="GitHub owner (org or user)")
    parser.add_argument("--repos-root", help="folder holding one clone per repository")
    parser.add_argument("--repos", help="repository names, comma separated")
    parser.add_argument("--test-command", help="command that runs the project tests")
    parser.add_argument("--base-branch", help="base branch for pull requests")
    parser.add_argument("--agent-program", help="claude, codex or other")
    parser.add_argument("--max-workers", help="how many author workers at once per repository")
    parser.add_argument("--output", default="coo.toml", help="config file to write (default: coo.toml)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    output = pathlib.Path(args.output).expanduser()
    if output.exists():
        print(f"coo-init: refusing to overwrite existing {output}", file=sys.stderr)
        return 1
    if not output.parent.is_dir():
        print(f"coo-init: output folder does not exist: {output.parent}", file=sys.stderr)
        return 1
    try:
        org = ask(args.org, "GitHub owner (org or user)", "", check_owner)
        repos_root = ask(args.repos_root, "Folder with clones", "~/src", check_repos_root)
        repos = ask(args.repos, "Repositories (comma separated)", "", check_repos)
        check_clones(repos_root, repos)
        test_command = ask(args.test_command, "Test command", "python3 -m unittest", check_test_command)
        base_branch = ask(args.base_branch, "Base branch", "main", check_base_branch)
        agent = ask(args.agent_program, "Agent program (claude, codex or other)", "claude", check_agent)
        workers = ask(args.max_workers, "Author workers at once per repository", "2", check_max_workers)
        answers = {
            "org": org,
            "repos_root": repos_root,
            "repos": repos,
            "test_command": test_command,
            "base_branch": base_branch,
            "agent_program": agent,
            "max_workers": workers,
        }
        text = config_text(answers)
        tomllib.loads(text)
    except InitError as exc:
        print(f"coo-init: {exc}", file=sys.stderr)
        return 1
    try:
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print(f"coo-init: refusing to overwrite existing {output}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"coo-init: cannot write {output}: {exc}", file=sys.stderr)
        return 1
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)
    if agent == "other":
        print("coo-init: edit [lanes.commands] in coo.toml for your agent program", file=sys.stderr)
    print(f"coo-init: wrote {output}")
    print("coo-init: next: python3 tools/coo-doctor.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
