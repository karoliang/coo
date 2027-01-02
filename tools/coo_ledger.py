"""Verdict and author ledger (one JSON object per line). Logic only; the CLI is coo-verdict.py.

Row kinds:
  author   {kind, repo, ref, session, ts}                           who wrote the bytes of branch `ref`
  verdict  {kind: review|security, repo, pr, head, lane, reviewer, author, verdict, out, ts}
  carried verdicts also include carried_from, naming the exact source head.

A verdict only counts when: its output file re-parses to the same verdict at the same head, the reviewer session is
not an author recorded for the branch (or named in the row's own author field), and, for lane-restricted checks,
its lane is allowed. The ledger is a plain local file: keep it mode 0600 and out of reach of worker sessions."""
import json, os, re, time

LINE = re.compile(r"^\s*verdict:\s*(PASS\+NOTES|PASS|FAIL|INCONCLUSIVE)\s+([0-9a-f]{40})\s*$", re.I | re.M)
KINDS = ("review", "security")
PASSING = ("PASS", "PASS+NOTES")

def parse_out(path):
    try:
        with open(path) as f: txt = f.read()
    except OSError:
        return None, None
    m = LINE.findall(txt)
    return (m[-1][0].upper(), m[-1][1].lower()) if m else (None, None)

def rows(cfg):
    p = cfg["site"]["verdicts_file"]
    if not os.path.exists(p): return []
    out = []
    with open(p) as f:
        for l in f:
            try: out.append(json.loads(l))
            except ValueError: pass
    return out

def append(cfg, row):
    p = cfg["site"]["verdicts_file"]; os.makedirs(os.path.dirname(p), exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as f: f.write(json.dumps(row) + "\n")

def same(a, b):
    return bool(a) and bool(b) and a.strip().lower() == b.strip().lower()

def authors_for(all_rows, repo, ref):
    return {x["session"].strip().lower() for x in all_rows
            if x.get("kind") == "author" and x.get("repo") == repo and x.get("ref") == ref and x.get("session")}

def row_reviewer(x, head, lanes=(), authors=frozenset()):
    """Normalized reviewer session when this row is a valid PASS at `head`, else None."""
    if lanes and x.get("lane") not in lanes: return None
    rev = (x.get("reviewer") or "").strip().lower()
    author = (x.get("author") or "").strip().lower()
    if not rev or not author or rev == author or rev in authors: return None
    v, h = parse_out(x.get("out", ""))
    return rev if v in PASSING and h == head else None

def status_reviewers(all_rows, repo, head, lanes=(), kind="review", authors=frozenset()):
    """(PASS, reviewer sessions) or (FAIL, set()) or (NONE, set()) for one kind at one exact head."""
    r = [x for x in all_rows if x.get("kind", "review") == kind and x.get("head") == head and x.get("repo") == repo]
    if any(x.get("verdict") == "FAIL" for x in r): return "FAIL", set()
    lastinc = max([x.get("ts", "") for x in r if x.get("verdict") == "INCONCLUSIVE"] or [""])
    revs = set()
    for x in r:
        if x.get("verdict") in PASSING and x.get("ts", "") > lastinc:
            rev = row_reviewer(x, head, lanes, authors)
            if rev: revs.add(rev)
    return ("PASS", revs) if revs else ("NONE", set())

def status(all_rows, repo, head, lanes=(), kind="review", authors=frozenset()):
    """PASS, FAIL or NONE for one kind at one exact head. `authors` are the recorded author sessions of the branch."""
    return status_reviewers(all_rows, repo, head, lanes, kind, authors)[0]

def record_verdict(cfg, repo, pr, head, lane, reviewer, author, out, kind="review"):
    """Append a verdict row. Raises ValueError (message is the refusal reason)."""
    if kind not in KINDS: raise ValueError("kind must be review or security")
    if not reviewer or not author: raise ValueError("--reviewer and --author session ids are required")
    if same(reviewer, author): raise ValueError("self-review refused: reviewer equals author")
    v, h = parse_out(out)
    if not v or h != head.lower(): raise ValueError("no verdict line for this exact head in the output file")
    append(cfg, {"kind": kind, "repo": repo, "pr": str(pr), "head": h, "lane": lane, "reviewer": reviewer.strip(),
                 "author": author.strip(), "verdict": v, "out": os.path.abspath(out), "ts": time.strftime("%FT%TZ", time.gmtime())})
    return v, h

def record_author(cfg, repo, ref, session):
    if not session or not ref: raise ValueError("--ref and --session are required")
    append(cfg, {"kind": "author", "repo": repo, "ref": ref, "session": session.strip(), "ts": time.strftime("%FT%TZ", time.gmtime())})

def record_carry(cfg, repo, pr, from_head, to_head, kind="review"):
    """Record an explicit carry only when a valid source PASS and output exist."""
    if kind not in KINDS: raise ValueError("kind must be review or security")
    from_head, to_head = from_head.lower(), to_head.lower()
    if not re.fullmatch(r"[0-9a-f]{40}", from_head) or not re.fullmatch(r"[0-9a-f]{40}", to_head):
        raise ValueError("carry heads must be 40-character lowercase SHAs")
    all_rows = rows(cfg)
    valid = valid_source(all_rows, repo, str(pr), from_head, kind, set())
    if not valid: raise ValueError(f"no valid source PASS {kind} verdict/output at {from_head}")
    append(cfg, {"kind": kind, "repo": repo, "pr": str(pr), "head": to_head, "carried_from": from_head,
                 "verdict": "PASS", "ts": time.strftime("%FT%TZ", time.gmtime())})
    return from_head, to_head

def valid_source_reviewers(all_rows, repo, pr, head, kind, seen, lanes=(), authors=frozenset()):
    """Reviewer sessions behind valid PASS rows at `head`, following carry chains."""
    if head in seen: return set()
    seen = seen | {head}
    matching = [x for x in all_rows if x.get("kind") == kind and x.get("repo") == repo
                and str(x.get("pr")) == str(pr) and x.get("head") == head]
    if any(x.get("verdict") == "FAIL" for x in matching): return set()
    lastinc = max([x.get("ts", "") for x in matching if x.get("verdict") == "INCONCLUSIVE"] or [""])
    revs = set()
    for x in matching:
        if x.get("carried_from"):
            if x.get("verdict") == "PASS":
                revs |= valid_source_reviewers(all_rows, repo, pr, x["carried_from"], kind, seen, lanes, authors)
            continue
        if x.get("verdict") not in PASSING: continue
        if x.get("ts", "") <= lastinc: continue
        rev = row_reviewer(x, head, lanes, authors)
        if rev: revs.add(rev)
    return revs

def valid_source(all_rows, repo, pr, head, kind, seen, lanes=(), authors=frozenset()):
    return bool(valid_source_reviewers(all_rows, repo, pr, head, kind, seen, lanes, authors))

def carried_reviewers(all_rows, repo, pr, head, lanes, kind, authors):
    """Reviewer sessions behind explicit carry rows backed by a valid source verdict/output."""
    pr = str(pr)
    target_inconclusive = max([x.get("ts", "") for x in all_rows
                               if x.get("kind") == kind and x.get("repo") == repo
                               and str(x.get("pr")) == pr and x.get("head") == head
                               and x.get("verdict") == "INCONCLUSIVE"] or [""])
    revs = set()
    for row in all_rows:
        source = row.get("carried_from")
        if (row.get("kind") != kind or row.get("repo") != repo or row.get("head") != head
                or str(row.get("pr")) != pr or row.get("verdict") != "PASS" or not source
                or target_inconclusive > row.get("ts", "")):
            continue
        revs |= valid_source_reviewers(all_rows, repo, pr, source, kind, set(), lanes, authors)
    return revs

def carried(all_rows, repo, pr, head, lanes, kind, authors):
    """Accept only an explicit carry row backed by a valid source verdict/output."""
    return bool(carried_reviewers(all_rows, repo, pr, head, lanes, kind, authors))

def check(cfg, repo, head, ref, kinds=("review",), lanes=(), pr="", seclanes=()):
    """Return (ok, reason). Requires a recorded author for `ref`, and a PASS of every kind at the exact head.
    When both review and security are required, their PASS rows must come from two different reviewer sessions."""
    allr = rows(cfg); head = head.lower(); authors = authors_for(allr, repo, ref)
    if not authors: return False, f"no author recorded for {ref}: cannot verify reviewer independence"
    if "security" in kinds and not seclanes: return False, "no security lane configured (lanes.security_lanes is empty)"
    reviewers = {}
    for k in kinds:
        ln = lanes if k == "review" else seclanes
        s, direct = status_reviewers(allr, repo, head, ln, k, authors)
        if s == "FAIL": return False, f"a FAIL {k} verdict exists at {head[:8]}"
        revs = set(direct)
        if not revs and pr:
            revs = carried_reviewers(allr, repo, pr, head, ln, k, authors)
        if not revs:
            return False, f"no valid PASS {k} verdict at {head[:8]} from a reviewer other than the author"
        reviewers[k] = revs
    if "review" in reviewers and "security" in reviewers:
        if not any(a != b for a in reviewers["review"] for b in reviewers["security"]):
            return False, (f"tier C needs two different reviewer sessions at {head[:8]}; "
                           f"the same reviewer cannot supply both review and security verdicts")
    return True, "ok"
