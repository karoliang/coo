#!/usr/bin/env python3
"""Ticket-is-the-spec parsing. A ticket carries one fenced block with task_class, tier,
allowed_files, check, expect (and optional split). parse_spec returns (dict, None) or (None, error)."""
import re

REQUIRED = ("task_class", "tier", "allowed_files", "check", "expect")
MAX_FILES = 8

def parse_spec(text, existing_files=None):
    blocks = [b for b in re.findall(r"```[a-zA-Z]*\n(.*?)```", text or "", re.S) if "task_class" in b]
    if not blocks:
        return None, "no fenced block with task_class"
    d, cur = {}, None
    for line in blocks[-1].splitlines():
        m = None if line.startswith((" ", "\t", "-")) else re.match(r"^([a-z_]+):\s*(.*)$", line.strip())
        if m:
            cur = m.group(1); d[cur] = [m.group(2).strip()] if m.group(2).strip() else []
        elif cur and line.strip():
            d[cur].append(line.strip().lstrip("-").strip())
    for k in REQUIRED:
        if not d.get(k):
            return None, f"missing field {k}"
    tier = d["tier"][0].strip(" `*").upper()[:1]
    if tier not in ("A", "B", "C"):
        return None, "bad tier"
    files, new = [], set()
    for x in d["allowed_files"]:
        for p in re.split(r"[,\s]+(?![^()]*\))", x):
            p = p.strip(" `[]'\"")
            if p.lower() in ("(new)", "new") and files:
                new.add(files[-1]); continue    # marker after a path
            if not p or p.lower() in ("(new)", "new", "new:"):
                continue
            isnew = bool(re.search(r"\(new\)", p, re.I)) or p.lower().startswith("new:")
            q = re.sub(r"\(new\)|^new:", "", p, flags=re.I).strip(" `")
            if q:
                files.append(q)
                if isnew: new.add(q)
    if not files:
        return None, "empty allowed_files"
    if len(files) > MAX_FILES:
        return None, f"more than {MAX_FILES} files without split"
    if existing_files is not None:
        bad = [p for p in files if p not in existing_files and p not in new]
        if bad:
            return None, "paths not on main: " + ", ".join(bad[:5])
    split = [s for s in d.get("split", []) if s and s.lower() not in ("none", "no", "n/a", "-", "[]")]
    return {"task_class": d["task_class"][0], "tier": tier, "files": files,
            "check": d["check"][0].strip(" `"), "expect": " ".join(d["expect"]), "split": split}, None

def allowed(path, allowed_files):
    return any(path == a or (a.endswith("/") and path.startswith(a)) for a in allowed_files)

SPEC_PROMPT = """NON-INTERACTIVE READ-ONLY RUN: there is no user. Do not change, create or delete any file, do not commit, push, or comment. Your only output is one fenced block.

You are a spec writer for {repo} issue #{n}: {title}.
Read the issue below and the code on origin/main (git fetch origin, then git show origin/main:PATH, git ls-tree, git grep). Inspect briefly, then answer.

Your final message must be ONLY one fenced block, exactly this ticket template:
task_class: CAN | NEEDS-DESIGN | OTHER   (CAN = a bounded change one author can finish in one PR)
tier: A | B | C
allowed_files: the smallest set of files, at most 8, comma separated, real paths on origin/main (mark each file the PR creates with " (new)")
check: ONE runnable command from the repo root that fails before the change and passes after
expect: the observable outcome when the check passes
split: none, or child ticket titles one per line starting with "- " when more than 8 files or more than one PR are needed

Tier rules: A = docs, tests, comments, renames, at most 3 files, no logic. B = normal code. C = migrations, auth, money, secrets, workflows, legal text. If unsure, tier up.
Slice rule: when the full issue is tier C or needs an owner decision, spec the smallest SAFE FIRST SLICE that is tier A or B with a real behavioural check, and list the gated remainder under split.

# Issue #{n}
{body}
"""
