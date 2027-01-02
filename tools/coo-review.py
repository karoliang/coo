#!/usr/bin/env python3
"""Run an independent review lane for a pull request at its exact head."""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import coo_config
import coo_ledger
import coo_lib
import spec


FIELDS = ("task_class", "tier", "allowed_files", "check", "expect")
USAGE = "usage: coo-review.py REPO PR (PR must be a positive number)"


def parse_args(argv):
    kind, lane, positional = "review", None, []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--kind", "--lane"):
            if i + 1 >= len(argv):
                sys.exit(USAGE)
            if arg == "--kind":
                kind = argv[i + 1]
            else:
                lane = argv[i + 1]
            i += 2
        elif arg.startswith("--kind="):
            kind = arg.split("=", 1)[1]
            i += 1
        elif arg.startswith("--lane="):
            lane = arg.split("=", 1)[1]
            i += 1
        elif arg.startswith("--"):
            sys.exit(USAGE)
        else:
            positional.append(arg)
            i += 1
    if len(positional) != 2 or not positional[1].isdigit() or int(positional[1]) < 1:
        sys.exit(USAGE)
    if kind not in ("review", "security"):
        sys.exit("coo-review: --kind must be review or security")
    return positional[0], positional[1], kind, lane


def run(argv, cwd=None, **kwargs):
    try:
        return subprocess.run(argv, cwd=cwd, text=True, capture_output=True, **kwargs)
    except FileNotFoundError:
        return subprocess.CompletedProcess(argv, 127, "", f"command not found: {argv[0]}")


def ticket_number(pr):
    text = (pr.get("title") or "") + "\n" + (pr.get("body") or "")
    match = re.search(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)\b", text)
    return match.group(1) if match else None


def ticket_spec(body):
    lines = body.splitlines()
    found = []
    for field in FIELDS:
        match = re.search(rf"(?m)^{re.escape(field)}\s*:\s*(.*)$", body)
        if not match:
            found.append(f"{field}: (missing)")
            continue
        value = match.group(1).strip()
        if field == "allowed_files" and not value:
            index = body[:match.start()].count("\n") + 1
            values = []
            for line in lines[index:]:
                if line and not line[0].isspace() and re.match(r"\w[\w_]*\s*:", line):
                    break
                if line.strip():
                    values.append(line.strip().lstrip("- "))
            value = "\n".join(f"  - {item}" for item in values) or "(missing)"
        found.append(f"{field}: {value or '(missing)'}")
    return "\n".join(found)


def redact_output(text):
    """Redact reviewer prose while leaving the final parseable verdict line intact."""
    matches = list(coo_ledger.LINE.finditer(text))
    if not matches:
        return coo_lib.redact(text)
    verdict_line = matches[-1]
    return (coo_lib.redact(text[:verdict_line.start()]) + verdict_line.group(0)
            + coo_lib.redact(text[verdict_line.end():]))


def git(repo_root, *args):
    return run(["git", "-C", str(repo_root), *args])


def main():
    repo, pr_number, kind, lane_arg = parse_args(sys.argv[1:])
    try:
        cfg = coo_config.load()
        coo_config.guard(cfg, "coo-review")
        slug = coo_config.slug(cfg, repo)
        repo_root = Path(cfg["site"]["repos_root"]) / repo
        if kind == "security":
            security_lanes = coo_config.opt(cfg, "lanes.security_lanes", [])
            if not isinstance(security_lanes, list) or not security_lanes:
                sys.exit("coo-review: no security lane configured (lanes.security_lanes is empty)")
            if lane_arg is None:
                lane = security_lanes[0]
            elif lane_arg not in security_lanes:
                sys.exit(f"coo-review: security lane '{lane_arg}' is not allowed by lanes.security_lanes")
            else:
                lane = lane_arg
            command = coo_config.opt(cfg, f"lanes.commands.{lane}") if lane else None
            if not isinstance(command, str) or not command.strip():
                sys.exit("coo-review: security lane command is not configured")
        else:
            lane = lane_arg if lane_arg is not None else coo_config.opt(cfg, "lanes.reviewer_lane")
            command = coo_config.opt(cfg, f"lanes.commands.{lane}") if lane else None
            if not lane or not isinstance(command, str) or not command.strip():
                sys.exit("coo-review: reviewer lane command is not configured")
        pr = coo_lib.gh_json(["pr", "view", pr_number, "-R", slug,
                              "--json", "headRefOid,headRefName,title,body,files,baseRefName"])
        if not isinstance(pr, dict):
            sys.exit("coo-review: could not read PR information from gh")
        head, ref = pr.get("headRefOid"), pr.get("headRefName")
        if not isinstance(head, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", head) or not ref:
            sys.exit("coo-review: PR is missing a valid headRefOid or headRefName")
        head = head.lower()
        number = ticket_number(pr)
        if not number:
            sys.exit("coo-review: PR title or body must link a ticket with Closes/Fixes/Resolves #N")
        ticket = coo_lib.gh_rest_author(slug, number)
        if not isinstance(ticket.get("body"), str):
            sys.exit("coo-review: could not read linked ticket body through gh REST")
        ledger_path = Path(cfg["site"]["verdicts_file"])
        if not ledger_path.is_file():
            sys.exit(f"coo-review: author ledger is missing ({ledger_path}); refusing review")
        authors = coo_ledger.authors_for(coo_ledger.rows(cfg), repo, ref)
        if not authors:
            sys.exit(f"coo-review: no author session recorded for {ref}; refusing review")
        reviewer = f"reviewer:{kind}:{lane}:{repo}:pr{pr_number}:{head[:8]}"
        if reviewer.lower() in authors:
            sys.exit("coo-review: generated reviewer session matches a recorded author session; refusing self-review")
        check_cmd = None
        if kind == "security":
            ticket_data, spec_error = spec.parse_spec(ticket["body"])
            if not ticket_data:
                sys.exit(f"coo-review: linked ticket spec is missing ({spec_error}); refusing to record security verdict")
            check_cmd = (ticket_data.get("check") or "").strip()
            if not check_cmd:
                sys.exit("coo-review: linked ticket has no check command; refusing to record security verdict")
        author = sorted(authors)[0]
        review_dir = repo_root / ".worktrees" / f"pr{pr_number}-review"
        if review_dir.exists() or review_dir.is_symlink():
            registered = git(repo_root, "worktree", "list", "--porcelain")
            status = git(review_dir, "status", "--porcelain", "--untracked-files=all")
            marker = f"worktree {review_dir.resolve()}"
            if (review_dir.is_symlink() or registered.returncode or status.returncode or status.stdout.strip()
                    or marker not in registered.stdout.splitlines()):
                sys.exit(f"coo-review: review folder is dirty or not a clean registered worktree; refusing to alter it: {review_dir}")
            removed = git(repo_root, "worktree", "remove", str(review_dir))
            if removed.returncode:
                sys.exit(f"coo-review: could not remove clean review worktree: "
                         f"{(removed.stderr or removed.stdout).strip()}")
        try:
            coo_lib.ensure_worktree_exclude(repo_root)
        except OSError as exc:
            sys.exit(f"coo-review: could not prepare product git exclude; refusing worktree creation: {exc}")
        review_dir.parent.mkdir(parents=True, exist_ok=True)
        fetched = git(repo_root, "fetch", "origin", f"pull/{pr_number}/head")
        if fetched.returncode:
            sys.exit(f"coo-review: could not fetch PR head: {(fetched.stderr or fetched.stdout).strip()}")
        made = git(repo_root, "worktree", "add", "--detach", str(review_dir), "FETCH_HEAD")
        if made.returncode:
            sys.exit(f"coo-review: could not create clean review worktree: {(made.stderr or made.stdout).strip()}")
        try:
            actual = git(review_dir, "rev-parse", "HEAD")
            if actual.returncode or actual.stdout.strip().lower() != head:
                sys.exit("coo-review: fetched worktree HEAD does not match PR headRefOid")
            state_work = Path(cfg["site"]["state_dir"]) / repo / "work"
            state_work.mkdir(parents=True, exist_ok=True)
            prompt = state_work / f"pr{pr_number}-review-prompt.md"
            output = state_work / f"pr{pr_number}-{lane}.out"
            contract_path = Path(__file__).resolve().parent.parent / "docs" / "REVIEW.md"
            contract = contract_path.read_text()
            pr_title = coo_lib.redact(pr.get("title") or "")
            pr_body = coo_lib.redact(pr.get("body") or "")
            base_ref = coo_lib.redact(pr.get("baseRefName") or "")
            files = coo_lib.redact(str(pr.get("files") or []))
            spec_text = ticket_spec(coo_lib.redact(ticket["body"]))
            prompt.write_text(
                f"Review repository {slug}, PR #{pr_number}, at exact head {head}.\n\n"
                f"PR title: {pr_title}\nBase: {base_ref}\n"
                f"Changed files: {files}\n\nPR body:\n{pr_body}\n\n"
                f"## Linked ticket #{number} spec\n\n{spec_text}\n\n"
                f"## Review contract from docs/REVIEW.md\n\n{contract.rstrip()}\n\n"
                f"Required final line: VERDICT: PASS|PASS+NOTES|FAIL|INCONCLUSIVE {head}\n"
            )
            output.unlink(missing_ok=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith("COO_")}
            env.update({"COO_PROMPT": str(prompt), "COO_OUT": str(output), "COO_LANE": lane,
                        "COO_REPO": repo, "COO_TAG": f"pr{pr_number}", "COO_WORKTREE": str(review_dir)})
            worker = run(["/bin/sh", "-c", command], cwd=review_dir, env=env)
            if worker.returncode:
                sys.exit(f"coo-review: reviewer lane command failed ({worker.returncode}): "
                         f"{(worker.stderr or worker.stdout).strip() or command}")
            if worker.stdout:
                raw_output = worker.stdout
            else:
                raw_output = output.read_text() if output.is_file() else ""
            output.write_text(redact_output(raw_output))
            verdict, verdict_head = coo_ledger.parse_out(str(output))
            if not verdict or verdict_head != head:
                sys.exit(f"coo-review: reviewer output has no verdict for exact head {head}; nothing recorded")
            if kind == "security":
                gate_env = {k: v for k, v in os.environ.items() if not k.startswith("COO_")}
                checked = run(["bash", "-c", check_cmd], cwd=review_dir, env=gate_env)
                if checked.returncode:
                    sys.exit(f"coo-review: ticket check failed ({checked.returncode}): "
                             f"{(checked.stderr or checked.stdout).strip()}; refusing to record security verdict")
            recorder = run([sys.executable, str(Path(__file__).with_name("coo-verdict.py")), "record",
                            "--kind", kind, "--repo", repo, "--pr", pr_number, "--head", head,
                            "--lane", lane, "--reviewer", reviewer, "--author", author, "--out", str(output)])
            if recorder.returncode:
                sys.exit(f"coo-review: could not record verdict: {(recorder.stderr or recorder.stdout).strip()}")
            print(recorder.stdout.strip())
            if verdict not in coo_ledger.PASSING:
                sys.exit(f"coo-review: recorded {verdict} verdict")
            return 0
        finally:
            removed = git(repo_root, "worktree", "remove", "--force", str(review_dir))
            if removed.returncode:
                sys.exit(f"coo-review: could not remove clean review worktree: "
                         f"{(removed.stderr or removed.stdout).strip()}")
    except (KeyError, OSError, ValueError) as exc:
        sys.exit(f"coo-review: {exc}")


if __name__ == "__main__":
    main()
