#!/usr/bin/env python3
"""Shared helpers: gh, worker listing and spawning, mailbox notes, logging, redaction."""
import json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import coo_config
import spec as specmod

def sh(argv, timeout=180):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return subprocess.CompletedProcess(argv, 127, "", f"coo: command not found: {argv[0]}")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 124, "", f"coo: command timed out: {argv[0]}")

def gh_json(args):
    r = sh(["gh", *args])
    if r.returncode != 0:
        print((r.stderr or "coo: gh command failed").splitlines()[0], file=sys.stderr)
        return None
    try: return json.loads(r.stdout)
    except ValueError: return None

def gh_rest_author(slug, number, kind="issues"):
    """Fetch issue or PR trust inputs through REST. Missing author association stays missing and untrusted."""
    data = gh_json(["api", f"repos/{slug}/{kind}/{number}"]) or {}
    return {"authorAssociation": data.get("author_association"), "body": data.get("body"),
            "labels": data.get("labels") or []}

def live_workers(cfg):
    """Titles of live worker terminals, one per line from lanes.list_cmd. Title format: '<lane> <repo> <tag>'."""
    try:
        argv = cfg["lanes"]["list_cmd"].split()
    except (KeyError, AttributeError):
        print("coo: worker list command is not configured", file=sys.stderr)
        return None
    if not argv:
        print("coo: worker list command is not configured", file=sys.stderr)
        return None
    r = sh(argv)
    if r.returncode != 0: return None
    return [l.strip() for l in r.stdout.splitlines() if l.strip()]

def live_for(titles, lanes, repo):
    return [t for t in titles if len(t.split()) >= 3 and t.split()[0] in lanes and t.split()[1] == repo]

def spawn(cfg, lane, repo, tag, prompt_file):
    r = sh(cfg["lanes"]["spawn_cmd"].split() + [lane, repo, tag, prompt_file])
    return r.returncode, (r.stdout or r.stderr).strip()[-120:]

SEAT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.md$")

def seat_ok(seat):
    """Seat names are single path components: letters, digits, '-', '_' and inner dots; never a leading dot, '..' or a slash."""
    return bool(isinstance(seat, str) and SEAT_RE.fullmatch(seat) and ".." not in seat)

def seat_dir(cfg, seat, sub):
    if not seat_ok(seat): raise ValueError(f"bad seat name {seat!r}")
    root = os.path.realpath(cfg["site"]["mailbox_root"]); d = os.path.realpath(os.path.join(root, seat, sub))
    if os.path.commonpath([root, d]) != root: raise ValueError("mailbox path escapes mailbox_root")
    return d

def ensure_worktree_exclude(repo):
    """Keep the local .worktrees folder out of git status without creating or editing .gitignore."""
    from pathlib import Path
    result = sh(["git", "-C", str(repo), "rev-parse", "--git-path", "info/exclude"])
    if result.returncode:
        raise OSError("cannot locate product git exclude file")
    exclude = Path(result.stdout.strip())
    if not exclude.is_absolute():
        exclude = Path(repo) / exclude
    try:
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.touch(exist_ok=True)
        lines = exclude.read_text(encoding="utf-8").splitlines()
        if not any(line.strip() in (".worktrees", ".worktrees/") for line in lines):
            with exclude.open("a", encoding="utf-8") as stream:
                stream.write("\n.worktrees/\n")
    except OSError as exc:
        raise OSError(f"cannot write .worktrees/ to product git exclude file: {exc}") from exc

def atomic_write(path, text, mode=0o600):
    tmp = os.path.join(os.path.dirname(path), "." + os.path.basename(path) + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as f: f.write(text)
    os.replace(tmp, path)

def note(cfg, seat, name, text, dry=False):
    """Write one mailbox note. Skipped under the kill switch; seat and file name are validated."""
    if dry or coo_config.killed(cfg): return
    if not NAME_RE.fullmatch(name): raise ValueError(f"bad note name {name!r}")
    d = seat_dir(cfg, seat, "inbox"); os.makedirs(d, exist_ok=True)
    atomic_write(os.path.join(d, name), text)

def trusted(issue, associations=("OWNER", "MEMBER", "COLLABORATOR"), label="coo-approved"):
    """True when automation may act on this issue: the author is an owner, member or collaborator, or a maintainer
    applied the trust label. A missing author_association fails closed."""
    if (issue.get("author_association") or "").upper() in {a.upper() for a in associations}: return True
    return bool(label) and label in {l["name"] for l in issue.get("labels", [])}

def trust_fn(cfg):
    assoc = coo_config.opt(cfg, "security.trusted_associations", ["OWNER", "MEMBER", "COLLABORATOR"])
    label = coo_config.opt(cfg, "security.trusted_label", "coo-approved")
    return lambda issue: trusted(issue, assoc, label)

MARKER = ".coo-state"

def state_unsafe(cfg):
    """Reason the state_dir must not be cleaned or marked, or None. Never '/', never the home directory, at least 3 components deep."""
    sd = os.path.realpath(cfg["site"]["state_dir"]); home = os.path.realpath(os.path.expanduser("~"))
    if sd == os.sep: return "state_dir is /"
    if sd == home: return "state_dir is the home directory"
    if len([c for c in sd.split(os.sep) if c]) < 3: return "state_dir is fewer than 3 components deep"
    if home.startswith(sd + os.sep): return "state_dir contains the home directory"
    return None

def ensure_state(cfg):
    """Create state_dir and its coo marker file (only for a safe state_dir). The cleaner refuses to apply without the marker."""
    if state_unsafe(cfg): return False
    sd = cfg["site"]["state_dir"]; os.makedirs(sd, exist_ok=True)
    m = os.path.join(sd, MARKER)
    if not os.path.exists(m):
        with open(m, "w") as f: f.write("created by coo; coo-clean may delete stale files under this directory\n")
    return True

def logger(cfg, name, dry):
    if not dry: ensure_state(cfg); os.makedirs(os.path.join(cfg["site"]["state_dir"], "logs"), exist_ok=True)
    path = os.path.join(cfg["site"]["state_dir"], "logs", name + ".log")
    def log(m):
        if not dry:
            with open(path, "a") as f: f.write(time.strftime("%F %T ") + m + "\n")
        print(("DRY " if dry else "") + m)
    return log

def redact(s):
    """Scrub secret-looking text before it goes into a prompt or log."""
    s = s or ""
    s = re.sub(r"(?i)((?:token|secret|password|passwd|api[_-]?key|authorization|bearer)[\w-]*\s*[:=]\s*)\S+", r"\1[REDACTED]", s)
    return re.sub(r"\b[A-Za-z0-9_\-]{40,}\b", "[REDACTED]", s)

def pr_references(pr):
    """Issue numbers one PR references (branch issue<N>, '#N' in title or body)."""
    nums = {int(x) for x in re.findall(r"issue(\d+)", pr.get("headRefName") or "")}
    nums |= {int(x) for x in re.findall(r"#(\d+)", (pr.get("title") or "") + " " + (pr.get("body") or ""))}
    return nums

def referenced_numbers(prs):
    """Issue numbers an open or merged PR already references (branch issue<N>, '#N' in title or body)."""
    taken = set()
    for p in prs:
        taken |= pr_references(p)
    return taken

CHECK_OK = {"SUCCESS", "SKIPPED", "NEUTRAL"}

def _check_name(c):
    return c.get("name") or c.get("context") or ""

def _check_state(c):
    return (c.get("conclusion") or c.get("state") or "PENDING").upper()

def check_failures(rollup, required=()):
    """Names/reasons of checks that are not green; empty means green. Missing or pending required checks fail,
    and no countable check result fails closed."""
    items = [c for c in (rollup or []) if isinstance(c, dict)]
    required = [r for r in (required or []) if r]
    if required:
        bad = []
        for req in required:
            hits = [c for c in items if _check_name(c) == req or _check_name(c).startswith(req + " (")]
            if not hits: bad.append(f"{req} (missing)")
            bad += [_check_name(c) or req for c in hits if _check_state(c) not in CHECK_OK]
        return bad
    if not items: return ["no checks reported"]
    return [_check_name(c) or "?" for c in items if _check_state(c) not in CHECK_OK]

def _finished_job_reason(pr, ticket, required=()):
    if not isinstance(pr, dict) or not pr: return "no PR"
    changed = pr.get("changedFiles")
    if not isinstance(changed, int) or isinstance(changed, bool): return "missing changedFiles"
    if changed < 1: return "no changed files"
    files = pr.get("files")
    if not isinstance(files, list): return "missing file list"
    if len(files) < changed: return f"file list truncated ({len(files)} of {changed})"
    allowed_files = ticket.get("files") if isinstance(ticket, dict) else None
    if not allowed_files and isinstance(ticket, str):
        parsed, err = specmod.parse_spec(ticket)
        if not parsed: return f"no valid ticket spec ({err})"
        allowed_files = parsed["files"]
    if not allowed_files: return "no valid ticket spec"
    paths = []
    for f in files:
        path = (f.get("path") or f.get("filename")) if isinstance(f, dict) else f
        if not isinstance(path, str) or not path: return "changed file path missing"
        paths.append(path)
    extra = [p for p in paths if not specmod.allowed(p, allowed_files)]
    if extra: return "outside allowed_files: " + ", ".join(extra[:8])
    bad = check_failures(pr.get("statusCheckRollup"), required)
    if bad: return "checks not green: " + ", ".join(bad[:8])
    return None

def finished_job(pr, ticket, required=()):
    """Pure finished-job check for an author run. Returns (ok, reason).
    ok only when a PR exists, changedFiles >= 1, the file list is not truncated, every changed file is inside the
    ticket's allowed_files, and the required checks are green. `ticket` is a parsed spec dict or raw ticket text."""
    reason = _finished_job_reason(pr, ticket, required)
    return reason is None, reason or "ok"
