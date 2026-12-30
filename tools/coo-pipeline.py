#!/usr/bin/env python3
"""coo-pipeline.py --repo NAME [--dry-run] [--fixture FILE.json]
Keep a repo's pipeline moving with no model call of its own.
Stage 1 SPEC:   unlabelled open issues get a read-only spec worker. Its finished ticket block is posted as a comment and
                appended to the issue body (autofill reads only the body). Tier A/B -> ready-for-author; tier C -> spec-proposed
                plus a mailbox note to the CEO seat. The tier is the higher of the worker's claim and tools/tier.py (fail up).
Stage 2 REWORK: open author PRs with a required check failing longer than checks.fail_age_minutes on the current head get a
                continuation author run (max 2 per head, 6 per PR), then a mailbox note. Workflow/CI PRs, drafts and held PRs
                are never auto-reworked.
Never merges, never pushes, never applies migrations. --dry-run never touches the network (use --fixture to exercise the selection)."""
import argparse, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_lib, coo_ledger, tier as tiermod, spec as specmod

EXCLUDE = {"ready-for-author", "lane-claimed", "lane-failed", "held", "owner", "owner-decision", "blocked", "parked",
           "needs-owner", "spec-proposed", "epic", "owner-hold", "needs-spec"}
SPEC_ATTEMPTS, REWORK_PER_HEAD, REWORK_PER_PR = 2, 2, 6

def prio(i):
    names = {l["name"] for l in i.get("labels", [])}
    return 0 if "P1" in names else 1 if "P2" in names else 2 if "P3" in names else 3

def spec_candidates(issues, open_prs, spec_state, workers, trust):
    """Issues that should get a spec worker now. `trust(issue)` is required in live use: strangers never reach a worker."""
    ref = coo_lib.referenced_numbers(open_prs)
    out = []
    for i in issues:
        n = i["number"]; names = {l["name"] for l in i.get("labels", [])}; ti = i["title"].strip()
        if "pull_request" in i or n in ref or names & EXCLUDE: continue
        if not trust(i): continue
        if re.match(r"(?i)^(epic|tracking)", ti) or "(tracking)" in ti.lower(): continue
        e = spec_state.get(str(n), {})
        if e.get("status") in ("launched", "posted") or e.get("attempts", 0) >= SPEC_ATTEMPTS: continue
        if any(re.search(rf"\bissue{n}(?!\d)", t) for t in workers): continue
        if re.search(r"(?m)^#+ *Spec", i.get("body") or ""): continue          # already specced by a human
        out.append(i)
    return sorted(out, key=lambda i: (prio(i), i["number"]))

def pr_trusted(pr, trust):
    """Rework only for same-repo PRs (never forks) by a trusted author. Missing fields fail closed."""
    if pr.get("isCrossRepository") is not False: return False
    return trust({"author_association": pr.get("authorAssociation"), "labels": pr.get("labels") or []})

def _ts(s, default):
    try: return time.mktime(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
    except ValueError: return default - 10**9   # unparseable time counts as old

def rework_due(pr, required, now, fail_age, rework_state, authored_by_us):
    """Return the list of failing required checks if this PR is due a rework run, else []."""
    if pr.get("isDraft") or {l["name"] for l in pr.get("labels") or []} & {"held", "blocked", "owner"}: return []
    if any((f.get("path") or "").startswith((".github/", ".circleci/")) for f in pr.get("files") or []): return []
    if not authored_by_us: return []
    fails = []
    for c in pr.get("statusCheckRollup") or []:
        nm = c.get("name") or c.get("context") or ""
        if not nm: continue
        req = any(nm == r or r in nm for r in required) if required else "advisory" not in nm.lower()
        if req and (c.get("conclusion") or c.get("state") or "").upper() == "FAILURE" and now - _ts(c.get("completedAt") or c.get("startedAt") or "", now) > fail_age:
            fails.append(c)
    return fails

def harvest(cfg, repo, slug, st, issues, workers, work, files, log, dry):
    """Post finished spec workers' ticket blocks. Spawned workers write <work>/<tag>-<lane>.out (see docs/lanes.md)."""
    lane = cfg["lanes"]["spec_lane"]; by = {i["number"]: i for i in issues}
    for key, e in list(st["spec"].items()):
        if e.get("status") != "launched": continue
        n = int(key); tag = f"issue{n}-spec"
        if any(t.split()[2:3] == [tag] for t in workers): continue
        out = os.path.join(work, f"{tag}-{lane}.out"); text = open(out).read() if os.path.exists(out) else ""
        if not text.strip() and time.time() - e.get("t", 0) < 900: continue
        i = by.get(n)
        if not i: e["status"] = "gone"; continue
        s, err = specmod.parse_spec(text, files)
        if s is None:
            log(f"#{n}: spec invalid ({err}); attempt {e['attempts']}")
            if not dry:
                e["status"] = "invalid"
                if e["attempts"] >= SPEC_ATTEMPTS: coo_lib.sh(["gh", "issue", "edit", str(n), "-R", slug, "--add-label", "needs-spec"])
            continue
        t = max(s["tier"], tiermod.classify(s["files"], cfg.get("tier", {}).get("repo_globs", {}).get(slug, []))[0])  # fail up
        block = (f"task_class: {s['task_class']}\ntier: {t}\nallowed_files: {', '.join(s['files'])}\ncheck: {s['check']}\nexpect: {s['expect']}\n"
                 + (("split:\n" + "\n".join(f"  - {x}" for x in s["split"]) + "\n") if s["split"] else ""))
        ready = t in ("A", "B")
        log(f"#{n}: spec valid tier={t} files={len(s['files'])} -> {'ready-for-author' if ready else 'spec-proposed'}")
        if dry: continue
        os.makedirs(work, exist_ok=True)
        cf = os.path.join(work, f"issue{n}-spec-comment.md"); coo_lib.atomic_write(cf, "Spec (auto)\n\n```\n" + block + "```\n")
        coo_lib.sh(["gh", "issue", "comment", str(n), "-R", slug, "--body-file", cf])
        if ready:
            bf = os.path.join(work, f"issue{n}-spec-body.md"); coo_lib.atomic_write(bf, (i.get("body") or "") + "\n\n## Spec (auto)\n\n" + block)
            coo_lib.sh(["gh", "issue", "edit", str(n), "-R", slug, "--body-file", bf, "--add-label", "ready-for-author"])
        else:
            coo_lib.sh(["gh", "issue", "edit", str(n), "-R", slug, "--add-label", "spec-proposed"])
            coo_lib.note(cfg, repo, f"spec-proposed-{n}.md", f"Spec proposed for {repo} #{n} ({i['title']}): tier {t}. Read the 'Spec (auto)' comment, then approve (append it to the body and add ready-for-author) or fix.\n")
        e["status"] = "posted"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--fixture")
    a = ap.parse_args(); cfg = coo_config.load(); repo = a.repo; slug = coo_config.slug(cfg, repo)
    caps = coo_config.caps(cfg, repo); log = coo_lib.logger(cfg, f"pipeline-{repo}", a.dry_run)
    coo_config.guard(cfg, "coo-pipeline", a.dry_run); trust = coo_lib.trust_fn(cfg)
    if a.dry_run and not a.fixture:
        log(f"[{repo}] plan: stage 1 spec (<= {caps['spec_per_run']} per run, <= {caps['spec_live']} live), stage 2 rework (<= {caps['rework_per_run']} per run)"); return
    sp = os.path.join(cfg["site"]["state_dir"], f"pipeline-state-{repo}.json"); work = os.path.join(cfg["site"]["state_dir"], repo, "work")
    try: st = json.load(open(sp))
    except Exception: st = {}
    st.setdefault("spec", {}); st.setdefault("rework", {})
    if a.fixture:
        fx = json.load(open(a.fixture)); issues, prs, workers = fx.get("issues", []), fx.get("prs", []), fx.get("workers", [])
        required = fx.get("required", cfg["checks"]["required_fallback"])
    else:
        workers = coo_lib.live_workers(cfg)
        if workers is None: log("worker list failed; aborting run"); return
        raw = coo_lib.gh_json(["api", "--paginate", "--slurp", f"repos/{slug}/issues?state=open&per_page=100&direction=asc"]) or []
        issues = [i for page in raw if isinstance(page, list) for i in page if isinstance(i, dict) and "pull_request" not in i]
        prs = coo_lib.gh_json(["pr", "list", "-R", slug, "--state", "open", "--limit", "100", "--json",
                               "number,headRefName,headRefOid,statusCheckRollup,isDraft,labels,files,title,body,isCrossRepository"]) or []
        for pr in prs:
            pr.update(coo_lib.gh_rest_author(slug, pr["number"], "pulls"))
        bp = coo_lib.sh(["gh", "api", f"repos/{slug}/branches/main/protection", "--jq", ".required_status_checks.contexts"])
        try: required = [c for c in json.loads(bp.stdout) if c]
        except ValueError: required = []
        required = required or cfg["checks"]["required_fallback"]
    if not a.fixture and not a.dry_run:
        coo_lib.sh(["git", "-C", os.path.join(cfg["site"]["repos_root"], repo), "fetch", "-q", "origin"])
        files = set(coo_lib.sh(["git", "-C", os.path.join(cfg["site"]["repos_root"], repo), "ls-tree", "-r", "--name-only", "origin/main"]).stdout.split())
        harvest(cfg, repo, slug, st, issues, workers, work, files, log, a.dry_run)
    lanes_spec = cfg["lanes"]["spec_lane"]; author = cfg["lanes"]["author_lane"]
    live_spec = [t for t in workers if t.startswith(f"{lanes_spec} {repo} ") and t.endswith("-spec")]
    cands = spec_candidates(issues, prs, st["spec"], workers, trust)
    room = min(caps["spec_per_run"], caps["spec_live"] - len(live_spec))
    log(f"[{repo}] spec candidates={len(cands)} live_spec={len(live_spec)} room={room}")
    launched = 0
    for i in cands[:max(room, 0)]:
        n = i["number"]
        if a.dry_run: log(f"would launch spec #{n}: {i['title'][:70]}"); launched += 1; continue
        os.makedirs(work, exist_ok=True); pf = os.path.join(work, f"issue{n}-spec-prompt.md")
        coo_lib.atomic_write(pf, specmod.SPEC_PROMPT.format(repo=repo, n=n, title=coo_lib.redact(i["title"]), body=coo_lib.redact(i.get("body"))))
        rc, out = coo_lib.spawn(cfg, lanes_spec, repo, f"issue{n}-spec", pf); log(f"spec #{n}: rc={rc} {out}")
        if rc != 0: break
        e = st["spec"].setdefault(str(n), {"attempts": 0}); e["attempts"] += 1; e["status"] = "launched"; e["t"] = time.time(); launched += 1
    now = time.time(); rw = 0
    for pr in prs:
        m = re.match(rf"^{re.escape(cfg['site']['org'])}/issue(\d+)$", pr.get("headRefName", ""))
        if not m or not (a.fixture or pr_trusted(pr, trust)): continue
        n = int(m.group(1)); tag = f"issue{n}"; num = pr["number"]; head = pr["headRefOid"]
        ours = os.path.exists(os.path.join(work, f"{tag}-autofill-prompt.md")) or bool(a.fixture)   # only PRs autofill authored
        fails = rework_due(pr, required, now, cfg["checks"]["fail_age_minutes"] * 60, st["rework"], ours)
        if not fails or any(f" {repo} {tag}" in t and t.split()[0] == author for t in workers): continue
        e = st["rework"].setdefault(str(num), {"head": head, "attempts": 0, "total": 0, "t": 0})
        if e["head"] != head: e["head"] = head; e["attempts"] = 0
        if e["t"] and now - e["t"] < 600: continue
        names = ", ".join(c.get("name") or c.get("context") for c in fails)
        if e["attempts"] >= REWORK_PER_HEAD or e["total"] >= REWORK_PER_PR:
            if e.get("stuck_head") != head:
                log(f"PR #{num}: rework stuck after {e['attempts']} attempts on {head[:8]}")
                coo_lib.note(cfg, repo, f"rework-stuck-{num}.md", f"Rework stuck: {repo} PR #{num} (issue #{n}) still fails {names} on head {head}. Fix by hand or close and rebuild.\n", a.dry_run)
                e["stuck_head"] = head
            continue
        if rw >= caps["rework_per_run"]: continue
        if a.dry_run: log(f"would rework PR #{num} head {head[:8]} failing {names}"); rw += 1; continue
        tail = ""
        for c in fails:
            mm = re.search(r"/actions/runs/(\d+)", c.get("detailsUrl") or "")
            if mm:
                r = coo_lib.sh(["gh", "run", "view", mm.group(1), "-R", slug, "--log-failed"])
                tail = coo_lib.redact("\n".join((r.stdout or r.stderr).splitlines()[-120:])); break
        base = os.path.join(work, f"{tag}-autofill-prompt.md"); pf = os.path.join(work, f"{tag}-rework-prompt-{e['total'] + 1}.md")
        coo_lib.atomic_write(pf, open(base).read() + f"\n\nREWORK (PR #{num}, attempt {e['attempts'] + 1} of {REWORK_PER_HEAD} on head {head}): required checks {names} fail. Last 120 log lines:\n```\n{tail}\n```\nFix only this failure inside the PR's existing files, continue from origin/{cfg['site']['org']}/{tag}, push to the same branch. No force push, no rebase, no new PR. If you cannot fix it inside the existing files, stop and state the failing command and output.\n")
        rc, out = coo_lib.spawn(cfg, author, repo, tag, pf); log(f"rework PR #{num}: rc={rc} {out}")
        if rc != 0: break
        coo_ledger.record_author(cfg, repo, f"{cfg['site']['org']}/{tag}", f"{author}:{repo}:{tag}:rw{e['total'] + 1}")
        e["attempts"] += 1; e["total"] += 1; e["t"] = now; rw += 1
    if not a.dry_run: os.makedirs(os.path.dirname(sp), exist_ok=True); coo_lib.atomic_write(sp, json.dumps(st, indent=1))
    log(f"[{repo}] done: spec_launched={launched} rework_launched={rw} open_prs={len(prs)} open_issues={len(issues)}")

if __name__ == "__main__": main()
