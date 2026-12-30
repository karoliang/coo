#!/usr/bin/env python3
"""Run the local coo gate at a PR head and post its commit status."""
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import coo_config


SHA_RE = re.compile(r"[0-9a-f]{40}\Z")


def run(argv, *, cwd=None, env=None, capture=False):
    return subprocess.run(
        argv,
        cwd=cwd,
        env=env,
        check=False,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )


def fail(message):
    print(f"coo-check-post: {message}", file=sys.stderr)
    return 1


def ensure_worktree_exclude(clone):
    result = run(["git", "-C", str(clone), "rev-parse", "--git-path", "info/exclude"], capture=True)
    if result.returncode:
        raise OSError("cannot locate product git exclude file")
    exclude = Path(result.stdout.strip())
    if not exclude.is_absolute():
        exclude = clone / exclude
    try:
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.touch(exist_ok=True)
        lines = exclude.read_text(encoding="utf-8").splitlines()
        if not any(line.strip() in (".worktrees", ".worktrees/") for line in lines):
            with exclude.open("a", encoding="utf-8") as stream:
                stream.write("\n.worktrees/\n")
    except OSError as exc:
        raise OSError(f"cannot write .worktrees/ to product git exclude file: {exc}") from exc


def resolve_head(pr_or_sha, slug):
    if SHA_RE.fullmatch(pr_or_sha):
        return pr_or_sha
    if not pr_or_sha.isdecimal() or pr_or_sha == "0":
        raise ValueError("PR_OR_SHA must be a 40-character lowercase SHA or a positive PR number")
    result = run(
        ["gh", "pr", "view", pr_or_sha, "-R", slug, "--json", "headRefOid"],
        capture=True,
    )
    if result.returncode:
        raise RuntimeError(f"could not resolve PR {pr_or_sha}: {(result.stderr or '').strip()}")
    try:
        import json
        head = json.loads(result.stdout)["headRefOid"]
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"gh returned invalid head SHA for PR {pr_or_sha}") from exc
    if not isinstance(head, str) or not SHA_RE.fullmatch(head):
        raise RuntimeError(f"gh returned invalid head SHA for PR {pr_or_sha}")
    return head


def post_status(slug, sha, state):
    description = f"coo-check {sha[:7]}: {'passed' if state == 'success' else 'failed'}"
    result = run([
        "gh", "api", f"repos/{slug}/statuses/{sha}",
        "-f", f"state={state}", "-f", "context=coo-check",
        "-f", f"description={description}",
    ], capture=True)
    if result.returncode:
        raise RuntimeError(f"could not post coo-check status: {(result.stderr or '').strip()}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or not argv[0] or not argv[1]:
        return fail("usage: coo-check-post.py REPO PR_OR_SHA")
    repo, pr_or_sha = argv
    try:
        cfg = coo_config.load()
        slug = coo_config.slug(cfg, repo)
        repos_root = Path(cfg["site"]["repos_root"])
        head = resolve_head(pr_or_sha, slug)
    except (SystemExit, KeyError, OSError, ValueError, RuntimeError) as exc:
        return fail(str(exc))
    if not shutil_which("gh"):
        return fail("gh is not installed or not on PATH")

    clone = repos_root / repo
    if not clone.is_dir():
        return fail(f"product clone not found: {clone}")
    fetched = run(["git", "-C", str(clone), "fetch", "origin"], capture=True)
    if fetched.returncode:
        return fail(f"could not fetch origin in {clone}: {(fetched.stderr or '').strip()}")
    fetched_head = run(["git", "-C", str(clone), "fetch", "origin", head], capture=True)
    if fetched_head.returncode:
        return fail(f"could not fetch head {head} from origin: {(fetched_head.stderr or '').strip()}")

    worktrees = clone / ".worktrees"
    try:
        ensure_worktree_exclude(clone)
        worktrees.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return fail(f"could not prepare product git exclude or worktree directory: {exc}")
    worktree = worktrees / f"check-{head}-{os.getpid()}"
    added = run(["git", "-C", str(clone), "worktree", "add", "--detach", str(worktree), head], capture=True)
    if added.returncode:
        return fail(f"could not create detached worktree at {head}: {(added.stderr or '').strip()}")

    gate_env = {key: value for key, value in os.environ.items() if not key.startswith("COO_")}
    command = cfg.get("repos", {}).get("check_command", "tools/coo-check.sh")
    try:
        words = shlex.split(command)
        first = words[0] if words else ""
    except ValueError:
        first = ""
    missing = False
    if first and ("/" in first or first.startswith(".")):
        gate_path = (worktree / first).resolve()
        try:
            gate_path.relative_to(worktree.resolve())
            missing = not gate_path.is_file()
        except ValueError:
            missing = True
    elif first:
        missing = shutil.which(first, path=gate_env.get("PATH")) is None
    else:
        missing = True
    try:
        if missing:
            print(f"coo-check-post: check command '{command}' from repos.check_command is missing", file=sys.stderr)
            gate_code = 127
            skip_status = True
        else:
            gate = run(["bash", "-c", command], cwd=worktree, env=gate_env)
            gate_code = gate.returncode
            skip_status = False
    except OSError as exc:
        print(f"coo-check-post: could not run gate: {exc}", file=sys.stderr)
        gate_code = 127
        skip_status = False
    finally:
        removed = run(["git", "-C", str(clone), "worktree", "remove", str(worktree)], capture=True)

    if skip_status:
        return 1
    state = "success" if gate_code == 0 else "failure"
    try:
        post_status(slug, head, state)
    except (OSError, RuntimeError) as exc:
        return fail(str(exc))
    if removed.returncode:
        return fail(f"gate status posted, but could not remove temporary worktree: {(removed.stderr or '').strip()}")
    if gate_code == 0:
        print(f"coo-check-post: coo-check success on {head[:7]}")
        return 0
    print(f"coo-check-post: coo-check failed on {head[:7]}")
    return 1


def shutil_which(command):
    from shutil import which
    return which(command)


if __name__ == "__main__":
    raise SystemExit(main())
