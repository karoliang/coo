#!/usr/bin/env python3
"""coo-reap.py [--apply] [--repo NAME] [--max N] [--ctx FILE.json] [--stale]
Worktree reaper. Walks `git worktree list --porcelain` of every configured repo; considers only worktrees whose real path is
under <repo>/<tidy.worktree_dir> (default .worktrees). Dry run unless --apply. Never uses --force and never rm -rf.
A worktree is removed only when ALL hold: not locked, not detached, no live worker title mentions it, its branch has no open PR,
the tree is clean (no tracked or untracked changes), it has been idle for tidy.worktree_min_idle_hours, and its work has landed
(HEAD is an ancestor of origin/<default>, or a merged PR for the branch has exactly this HEAD). Unknown state (worker list or
gh failed) means skip. Commits not on any remote are first kept under refs/archive/<date>/<branch>. At most --max removals
per run (tidy.max_worktrees_per_run, default 20). --stale only reports lanes with a live worker but no activity for
tidy.stale_lane_minutes (default 45); with --apply it also drops one note per lane into the repo's seat inbox.
--ctx supplies {"live": [...titles], "open_heads": [...], "merged": {"branch": "oid"}} instead of asking the host (tests, dry runs)."""
import argparse, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_lib

def git(path, *a):
    return subprocess.run(["git", "-C", path, *a], capture_output=True, text=True)

def worktrees(repo):
    out, cur = [], {}
    for line in git(repo, "worktree", "list", "--porcelain").stdout.splitlines() + [""]:
        if not line.strip():
            if cur: out.append(cur); cur = {}
            continue
        k, _, v = line.partition(" "); cur[k] = v or True
    return out

def under(path, root):
    try: return os.path.commonpath([os.path.realpath(root), os.path.realpath(path)]) == os.path.realpath(root) and os.path.realpath(path) != os.path.realpath(root)
    except ValueError: return False

def last_activity(path):
    """Newest of: HEAD commit time, mtime of the worktree's HEAD file, mtimes of up to 200 changed or untracked files.
    The index is deliberately not used: `git status` itself rewrites it."""
    t = [float(git(path, "log", "-1", "--format=%ct").stdout.strip() or 0)]
    hd = git(path, "rev-parse", "--git-path", "HEAD").stdout.strip()
    if hd:
        hp = hd if os.path.isabs(hd) else os.path.join(path, hd)
        if os.path.exists(hp): t.append(os.path.getmtime(hp))
    for f in git(path, "ls-files", "-m", "-o", "--exclude-standard").stdout.splitlines()[:200]:
        try: t.append(os.path.getmtime(os.path.join(path, f)))
        except OSError: pass
    return max(t)

def is_live(titles, wt, branch):
    keys = {os.path.basename(wt.rstrip("/")), branch.split("/")[-1]}
    return any(k in t.split() for t in titles for k in keys)

def decide(repo, wt, root, ctx, min_idle, now, default_ref):
    """Return (action, reason): action is remove, prune, or skip."""
    p = wt["worktree"]
    if not under(p, root): return "skip", "outside worktree dir"
    if not os.path.exists(p): return "prune", "directory missing"
    if os.path.islink(p): return "skip", "symlink"
    if wt.get("locked"): return "skip", "locked"
    br = (wt.get("branch") or "").removeprefix("refs/heads/")
    if not br: return "skip", "detached or bare"
    if ctx["live"] is None: return "skip", "liveness unknown"
    if is_live(ctx["live"], p, br): return "skip", "live worker"
    if ctx["open_heads"] is None: return "skip", "PR state unknown"
    if br in ctx["open_heads"]: return "skip", "open PR"
    if now - last_activity(p) < min_idle: return "skip", "recent activity"
    if git(p, "status", "--porcelain").stdout.strip(): return "skip", "dirty"
    head = git(p, "rev-parse", "HEAD").stdout.strip()
    landed = git(p, "merge-base", "--is-ancestor", head, default_ref).returncode == 0 or ctx["merged"].get(br) == head
    if not landed: return "skip", "work not landed"
    return "remove", "landed"

def archive_ref(repo, wt, br, log):
    """Keep commits that exist on no remote under refs/archive/<date>/<branch>. Returns True when safe to remove."""
    head = git(wt, "rev-parse", "HEAD").stdout.strip()
    r = git(wt, "rev-list", "--count", head, "--not", "--remotes"); cnt = r.stdout.strip()
    if r.returncode != 0 or not cnt.isdigit(): log(f"cannot count unique commits of {br}; not removing"); return False   # fail closed
    if cnt == "0": return True
    base = f"refs/archive/{time.strftime('%F')}/{re.sub(r'[^A-Za-z0-9._-]+', '-', br)}"; ref, n = base, 1
    while git(repo, "rev-parse", "-q", "--verify", ref).returncode == 0:
        n += 1; ref = f"{base}-{n}"
    if git(repo, "update-ref", ref, head).returncode != 0: return False
    log(f"archived unique commits of {br} at {ref}"); return True

def load_ctx(cfg, slug, path):
    if path:
        with open(path) as f: d = json.load(f)
        return {"live": d.get("live"), "open_heads": set(d["open_heads"]) if d.get("open_heads") is not None else None, "merged": d.get("merged", {})}
    op = coo_lib.gh_json(["pr", "list", "-R", slug, "--state", "open", "--limit", "200", "--json", "headRefName"])
    mp = coo_lib.gh_json(["pr", "list", "-R", slug, "--state", "merged", "--limit", "200", "--json", "headRefName,headRefOid"])
    return {"live": coo_lib.live_workers(cfg), "open_heads": None if op is None else {x["headRefName"] for x in op},
            "merged": {x["headRefName"]: x["headRefOid"] for x in (mp or [])}}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--apply", action="store_true"); ap.add_argument("--repo"); ap.add_argument("--max", type=int)
    ap.add_argument("--ctx"); ap.add_argument("--stale", action="store_true"); a = ap.parse_args(); cfg = coo_config.load()
    coo_config.guard(cfg, "coo-reap", not a.apply)
    log = coo_lib.logger(cfg, "tidy", not a.apply)
    cap = a.max or coo_config.opt(cfg, "tidy.max_worktrees_per_run", 20)
    min_idle = float(coo_config.opt(cfg, "tidy.worktree_min_idle_hours", 6)) * 3600
    stale_s = float(coo_config.opt(cfg, "tidy.stale_lane_minutes", 45)) * 60
    wdir = coo_config.opt(cfg, "tidy.worktree_dir", ".worktrees"); removed = 0; now = time.time()
    for name in ([a.repo] if a.repo else cfg["repos"]["names"]):
        repo = os.path.join(cfg["site"]["repos_root"], name)
        if not os.path.exists(os.path.join(repo, ".git")): continue
        ctx = load_ctx(cfg, coo_config.slug(cfg, name), a.ctx); root = os.path.join(repo, wdir)
        default_ref = "origin/" + (git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").stdout.strip().removeprefix("origin/") or "main")
        for wt in worktrees(repo)[1:]:
            br = (wt.get("branch") or "").removeprefix("refs/heads/")
            if a.stale:
                if under(wt["worktree"], root) and ctx["live"] and br and is_live(ctx["live"], wt["worktree"], br) and now - last_activity(wt["worktree"]) > stale_s:
                    tag = os.path.basename(wt["worktree"]); log(f"stale lane {name}:{tag} idle > {int(stale_s // 60)} min")
                    if a.apply: coo_lib.note(cfg, name, f"stale-lane-{re.sub(r'[^A-Za-z0-9._-]', '-', tag)}.md", f"Stale lane in {name}: worker {tag} has had no commit or file change for over {int(stale_s // 60)} minutes. Inspect it, or relabel the ticket so autofill can retry.\n")
                continue
            act, why = decide(repo, wt, root, ctx, min_idle, now, default_ref)
            if act == "skip": log(f"skip {name}:{os.path.basename(wt['worktree'])} ({why})"); continue
            if act == "prune":
                log(f"prune {name}:{wt['worktree']} ({why})")
                if a.apply: git(repo, "worktree", "prune")
                continue
            if removed >= cap: log(f"cap of {cap} removals reached; stopping"); break
            log(f"remove {name}:{os.path.basename(wt['worktree'])} ({br}, {why})"); removed += 1
            if a.apply:
                if not archive_ref(repo, wt["worktree"], br, log): log("archive failed; not removing"); continue
                r = git(repo, "worktree", "remove", "--", wt["worktree"])
                if r.returncode != 0: log(f"git refused to remove it, left in place: {r.stderr.strip()[:120]}")
    log(f"reap done removed_or_planned={removed} apply={a.apply}")

if __name__ == "__main__": main()
