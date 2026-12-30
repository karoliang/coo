#!/usr/bin/env python3
"""coo-lint-repo.py [--root DIR] : repository hygiene gate (run by coo-check.sh and CI). Checks tracked files only.
  1 private identifiers: every regex in .github/private-denylist.txt (generic shapes), plus an optional private list named by
    COO_DENYLIST_EXTRA or .github/private-denylist.local (gitignored; keep real names there, never in the repo)
  2 size and layout: file size, no binaries, line limits per kind, root files on an allowlist, forbidden tracked names
  3 house style: no em-dashes in markdown
  4 commit identity: every author and committer email matches .github/allowed-authors.txt; names and messages of all commits
    and all tracked file names are also scanned with the denylist
  5 VERSION is semver and has a CHANGELOG section
Exit 0 clean, 1 findings (printed one per line)."""
import argparse, fnmatch, os, re, subprocess, sys

MAX_BYTES = 500_000
LIMITS = [("tools/", (".py", ".sh"), 400), ("skills/", (".md",), 150), ("docs/", (".md",), 200), ("", ("README.md",), 200)]
ROOT_OK = {"README.md", "LICENSE", "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md", "VERSION", "CODE_OF_CONDUCT.md",
           "coo.example.toml", ".pre-commit-config.yaml", "pyproject.toml", ".gitignore", ".gitattributes", ".editorconfig", ".gitleaks.toml"}
BAD_NAME = re.compile(r"(^|/)(\.env(\..*)?|coo\.toml|verdicts\.jsonl|decisions-log.*|__pycache__|\.worktrees|mailbox|state)(/|$)"
                      r"|\.(log|out|bak|orig|lock|pem|key|pyc)$")
EMDASH = "—"

def patterns(path):
    if not path or not os.path.exists(path): return []
    out = []
    for l in open(path, encoding="utf-8"):
        l = l.rstrip("\n")
        if l.strip() and not l.lstrip().startswith("#"): out.append(re.compile(l))
    return out

def scan_text(text, pats):
    """(line number, pattern) for every denylist hit."""
    return [(n, p.pattern) for n, line in enumerate(text.splitlines(), 1) for p in pats if p.search(line)]

def line_limit(rel):
    for prefix, exts, lim in LIMITS:
        if rel.startswith(prefix) and rel.endswith(exts) and (prefix or "/" not in rel): return lim
    return None

def tracked(root):
    r = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, text=True)
    return [f for f in r.stdout.split("\0") if f] if r.returncode == 0 else []

def author_emails(root):
    r = subprocess.run(["git", "-C", root, "log", "--all", "--format=%ae%n%ce"], capture_output=True, text=True)
    return sorted({l.strip() for l in r.stdout.splitlines() if l.strip()}) if r.returncode == 0 else []

def history(root):
    """(hash, author name, committer name and full message) for every commit."""
    r = subprocess.run(["git", "-C", root, "log", "--all", "--format=%H%x00%an%n%cn%n%B%x01"], capture_output=True, text=True)
    return [(x.split("\0", 1)[0].strip(), x.split("\0", 1)[1]) for x in r.stdout.split("\x01") if "\0" in x] if r.returncode == 0 else []

def lint(root):
    bad = []; files = tracked(root)
    deny = os.path.join(root, ".github", "private-denylist.txt")
    pats = patterns(deny) + patterns(os.environ.get("COO_DENYLIST_EXTRA") or os.path.join(root, ".github", "private-denylist.local"))
    if not patterns(deny): bad.append(".github/private-denylist.txt missing or empty")
    for rel in files:
        p = os.path.join(root, rel)
        if not os.path.isfile(p): continue
        if "/" not in rel and rel not in ROOT_OK: bad.append(f"{rel}: not an allowed root file")
        if BAD_NAME.search(rel): bad.append(f"{rel}: forbidden tracked name")
        data = open(p, "rb").read()
        if len(data) > MAX_BYTES: bad.append(f"{rel}: over {MAX_BYTES} bytes")
        if b"\0" in data: bad.append(f"{rel}: binary file"); continue
        text = data.decode("utf-8", "replace"); lim = line_limit(rel)
        if lim and text.count("\n") > lim: bad.append(f"{rel}: {text.count(chr(10))} lines, limit {lim}")
        if rel.endswith(".md") and EMDASH in text: bad.append(f"{rel}: em-dash (house style)")
        if rel not in (".github/private-denylist.txt", ".github/allowed-authors.txt"):
            bad += [f"{rel}:{n}: private-identifier pattern {pat!r}" for n, pat in scan_text(text, pats)]
    allow = [l.strip() for l in open(os.path.join(root, ".github", "allowed-authors.txt")) if l.strip() and not l.startswith("#")] \
        if os.path.exists(os.path.join(root, ".github", "allowed-authors.txt")) else []
    if not allow: bad.append(".github/allowed-authors.txt missing or empty")
    bad += [f"file name {rel!r}: private-identifier pattern {pat!r}" for rel in files for _, pat in scan_text(rel, pats)]
    for h, text in history(root):
        if text.strip(): bad += [f"commit {h[:8]}: line {n}: private-identifier pattern {pat!r}" for n, pat in scan_text(text, pats)]
    bad += [f"commit email {e!r} not in allowed-authors" for e in author_emails(root) if not any(fnmatch.fnmatch(e, a) for a in allow)]
    vp = os.path.join(root, "VERSION")
    if os.path.exists(vp):
        v = open(vp).read().strip()
        if not re.fullmatch(r"\d+\.\d+\.\d+", v): bad.append(f"VERSION {v!r} is not semver")
        elif f"## [{v}]" not in open(os.path.join(root, "CHANGELOG.md")).read(): bad.append(f"CHANGELOG.md has no section for {v}")
    return bad

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    root = os.path.abspath(ap.parse_args().root); bad = lint(root)
    for b in bad: print("lint: " + b)
    print("lint: clean" if not bad else f"lint: {len(bad)} finding(s)"); sys.exit(1 if bad else 0)

if __name__ == "__main__": main()
