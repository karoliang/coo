#!/usr/bin/env python3
"""Launch outcome ledger: one JSON line per worker launch and one per outcome, so "why did 64% of launches not end in a PR" has an answer.
File: site.launches_file, else <state_dir>/launches.jsonl (plain local file, mode 0600).

  coo_launches.py launch  --repo R --lane L --tag T [--worktree W] [--terminal H]             prints the launch id
  coo_launches.py outcome --id ID --outcome OUTCOME [--reason TEXT] [--pr N] [--verdict V] [--repo R --lane L --tag T]
  coo_launches.py refuse  --repo R --lane L --tag T --reason TEXT [--outcome failed]           a refused launch (default refused_by_governor)
  coo_launches.py report  [--window 24h] [--sweep 8h] [--json]

Outcomes: pr_opened, verdict_written, no_change, refused_by_governor, failed, timeout, killed.
Your spawn command calls `launch` before it starts a worker, and the worker's finish step (or a wrapper) calls `outcome`. A launch with no
outcome after --sweep counts as killed in the report (inferred, never written back). `record` links an observed outcome to the latest
waiting launch for repo/tag, or starts a launch line when none is waiting. Logging never raises into the caller: use `|| true`."""
import argparse, collections, json, os, re, sys, time, uuid
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

OUTCOMES = ("pr_opened", "verdict_written", "no_change", "refused_by_governor", "failed", "timeout", "killed")
GOOD = ("pr_opened", "verdict_written")

def path(cfg):
    return (cfg.get("site", {}).get("launches_file")) or os.path.join(cfg["site"]["state_dir"], "launches.jsonl")

def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")

def append(p, row):
    parent = os.path.dirname(p)
    if parent: os.makedirs(parent, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as f: f.write(json.dumps(row, separators=(",", ":")) + "\n")

def read(p):
    out = []
    try:
        with open(p) as f:
            for l in f:
                try: out.append(json.loads(l))
                except ValueError: pass
    except OSError: pass
    return out

def launch(p, repo, lane, tag, worktree=None, terminal=None):
    lid = uuid.uuid4().hex
    append(p, {"ev": "launch", "ts": now(), "id": lid, "repo": repo, "lane": lane, "tag": tag, "worktree": worktree, "terminal": terminal, "pid": os.getppid()})
    return lid

def outcome(p, lid, name, reason="", pr=None, verdict=None, repo=None, lane=None, tag=None):
    if name not in OUTCOMES: raise ValueError(f"bad outcome {name}")
    base = next((r for r in reversed(read(p)) if r.get("ev") == "launch" and r.get("id") == lid), {}) if lid else {}
    append(p, {"ev": "outcome", "ts": now(), "id": lid, "repo": base.get("repo", repo), "lane": base.get("lane", lane), "tag": base.get("tag", tag),
               "outcome": name, "reason": (reason or "")[:160], "pr": pr, "verdict": verdict})

def pending_launch(p, repo, tag):
    """Id of the latest launch for repo/tag that has no outcome yet, else None."""
    rows = read(p)
    done = {r.get("id") for r in rows if r.get("ev") == "outcome" and r.get("id")}
    for r in reversed(rows):
        if r.get("ev") == "launch" and r.get("repo") == repo and r.get("tag") == tag and r.get("id") not in done:
            return r.get("id")
    return None

def record(p, name, reason="", pr=None, repo=None, lane=None, tag=None):
    """Record an outcome for the latest waiting launch of repo/tag, starting a launch line when none is waiting."""
    if name not in OUTCOMES: raise ValueError(f"bad outcome {name}")
    lid = pending_launch(p, repo, tag) or launch(p, repo, lane, tag)
    outcome(p, lid, name, reason, pr=pr, repo=repo, lane=lane, tag=tag)
    return lid

def dur(s):
    m = re.fullmatch(r"(\d+)([mhd])", s)
    if not m: raise ValueError(f"bad duration {s} (use 90m, 24h, 7d)")
    return int(m.group(1)) * {"m": 60, "h": 3600, "d": 86400}[m.group(2)]

def stamp(s):
    try: return datetime.fromisoformat(s).timestamp()
    except (TypeError, ValueError): return 0

def build(p, window, sweep, at=None):
    """{(repo, lane): {launches, refused, ok, outcomes, reasons}} for events inside the window."""
    at = at or time.time(); lo = at - window
    launches, outs, refused = {}, {}, []
    for r in read(p):
        t = stamp(r.get("ts"))
        if t < lo: continue
        if r.get("ev") == "launch": launches[r["id"]] = (r, t)
        elif r.get("ev") == "outcome": (outs.__setitem__(r["id"], r) if r.get("id") else refused.append(r))
    st = collections.defaultdict(lambda: {"launches": 0, "refused": 0, "ok": 0, "outcomes": collections.Counter(), "reasons": collections.Counter()})
    for lid, (r, t) in launches.items():
        s = st[(r.get("repo"), r.get("lane"))]; s["launches"] += 1; o = outs.get(lid)
        if o: name, why = o["outcome"], o.get("reason", "")
        elif at - t > sweep: name, why = "killed", "no outcome recorded (inferred)"
        else: name, why = "running", ""
        s["outcomes"][name] += 1
        if name in GOOD: s["ok"] += 1
        elif name != "running" and why: s["reasons"][f"{name}: {why}"] += 1
    for r in refused:
        s = st[(r.get("repo"), r.get("lane"))]; s["refused"] += 1; s["reasons"][f"{r['outcome']}: {r.get('reason', '')}"] += 1
    return st

def render(st, window_label):
    lines = [f"launch ledger, window {window_label}"]
    if not st: return "\n".join(lines + ["no launches in window"])
    lines.append(f"{'repo':22} {'lane':16} {'launch':>6} {'refused':>7} {'pr/verd':>8} {'share':>6}  outcomes / top reasons")
    tl = tk = 0
    for (repo, lane), s in sorted(st.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        tl += s["launches"]; tk += s["ok"]; share = f"{100 * s['ok'] // s['launches']}%" if s["launches"] else "-"
        lines.append(f"{str(repo):22} {str(lane):16} {s['launches']:>6} {s['refused']:>7} {s['ok']:>8} {share:>6}  " + ", ".join(f"{k}={v}" for k, v in s["outcomes"].most_common()))
        lines += [f"{'':56}  - {n}x {why}" for why, n in s["reasons"].most_common(3)]
    return "\n".join(lines + [f"TOTAL launches {tl}, ended in PR or verdict {tk} ({100 * tk // tl if tl else 0}%)"])

def main(argv=None):
    import coo_config
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0]); sp = ap.add_subparsers(dest="cmd", required=True)
    launch_parser = sp.add_parser("launch")
    for a in ("repo", "lane", "tag", "worktree", "terminal"): launch_parser.add_argument("--" + a)
    outcome_parser = sp.add_parser("outcome")
    for a in ("id", "outcome", "reason", "pr", "verdict", "repo", "lane", "tag"): outcome_parser.add_argument("--" + a)
    refuse_parser = sp.add_parser("refuse")
    for a in ("repo", "lane", "tag", "reason", "outcome"): refuse_parser.add_argument("--" + a)
    report_parser = sp.add_parser("report")
    report_parser.add_argument("--window", default="24h"); report_parser.add_argument("--sweep", default="8h"); report_parser.add_argument("--json", action="store_true")
    a = ap.parse_args(argv); cfg = coo_config.load(); p = path(cfg)
    if a.cmd == "report":
        st = build(p, dur(a.window), dur(a.sweep))
        print(json.dumps({f"{k[0]}/{k[1]}": {**v, "outcomes": dict(v["outcomes"]), "reasons": dict(v["reasons"])} for k, v in st.items()}, indent=1) if a.json else render(st, a.window)); return
    coo_config.guard(cfg, "coo-launches")
    if a.cmd == "launch": print(launch(p, a.repo, a.lane, a.tag, a.worktree, a.terminal))
    elif a.cmd == "refuse": outcome(p, None, a.outcome or "refused_by_governor", a.reason, repo=a.repo, lane=a.lane, tag=a.tag)
    else:
        try: outcome(p, a.id, a.outcome, a.reason, a.pr, a.verdict, a.repo, a.lane, a.tag)
        except ValueError as e: sys.exit(str(e))

if __name__ == "__main__":
    main()
