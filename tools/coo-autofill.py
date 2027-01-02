#!/usr/bin/env python3
"""coo-autofill.py --repo NAME [--dry-run] [--fixture FILE.json]
Keep a repo's author lanes full with no model call of its own.
When live authors < cap, take the oldest open issue labelled ready-for-author (not held, claimed, blocked),
skip any issue that already has a live worker, an open PR or a recently merged PR, launch the author lane with the
ticket body as the spec, then label it lane-claimed. A claimed issue whose author ended with no PR gets up to 2
continuation runs, then lane-failed and a mailbox note to the repo's CEO seat.
--dry-run never touches the network: it reads --fixture (issues, open_prs, merged_prs, workers) or prints the plan."""
import argparse, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_lib, coo_ledger, tier as tiermod, spec as specmod

SKIP = {"held", "lane-claimed", "blocked", "owner-decision", "needs-spec", "lane-failed"}
PROMPT = """NON-INTERACTIVE RUN: there is no user and no reviewer to answer questions. Change code, run the checks, push the branch and open the PR in this one run. A final message that says you inspected, planned or are blocked on unclear scope, without a pushed branch and PR, counts as a failed run. Inspect briefly (at most ten commands), then edit.

You are an author for {repo} issue #{n}: {title}.
The issue body is the spec. Its allowed_files and check command are binding. Work only in your worktree (cwd) on branch {branch}. git fetch origin; if the branch exists locally or on origin, check it out and continue from it (never reset it); otherwise create it from origin/main. Do not stop to ask about the checkout.
Commit your changes first. Then run the ticket check and the repo gate ({gate}) at the committed tree. If either fails, fix the issue, commit the fix, and run both checks again at the new committed tree. After they pass, push and open a PR with gh pr create (title references #{n}, body says "Closes #{n}" and carries the check output). At most two rework attempts; if blocked, state the exact failing command and output and stop.
Never force-push, apply migrations, touch secrets, or change files outside allowed_files. Never review your own work.

# Issue #{n}
{body}
"""

def lane_for(cfg, body):
    m = re.search(r"^allowed_files:\s*(.+)$", body or "", re.M | re.I)
    big = cfg["lanes"]["author_lane_big"]; small = cfg["lanes"]["author_lane"]
    if not m: return big
    paths = [x.strip(" `[]'\"") for x in re.split(r"[,\s]+", m.group(1)) if x.strip(" `[]'\"")]
    t = tiermod.classify(paths)[0] if paths else "C"
    return small if t in ("A", "B") else big

def pr_state(pr, issue, required):
    """(finished, reason) for an open PR against its ticket issue; fail closed when the spec is missing."""
    s, err = specmod.parse_spec(issue.get("body"))
    if not s:
        reason = f"no valid ticket spec ({err})"
        return s is not None, reason
    return coo_lib.finished_job(pr, s, required)

def branch_changed(cfg, repo, tag):
    """True when the issue branch has commits not on origin/main; False when there is no branch or no such commits."""
    root = os.path.join(cfg["site"]["repos_root"], repo)
    branch = f"{cfg['site']['org']}/{tag}"
    for ref in (f"refs/remotes/origin/{branch}", f"refs/heads/{branch}"):
        r = coo_lib.sh(["git", "-C", root, "rev-list", "--count", ref, "--not", "origin/main"])
        if r.returncode == 0:
            try:
                if int((r.stdout or "0").strip() or "0") > 0: return True
            except ValueError:
                pass
    return False

def record_outcome(cfg, repo, lane, tag, outcome, reason="", pr=None):
    """Best-effort launch ledger outcome; a missing or unwritable ledger never breaks autofill."""
    try:
        import coo_launches
        coo_launches.record(coo_launches.path(cfg), outcome, reason, pr=pr, repo=repo, lane=lane, tag=tag)
    except Exception:
        pass

def record_once(e, key, cfg, repo, lane, tag, outcome, reason="", pr=None):
    if e.get("reported") == key: return
    record_outcome(cfg, repo, lane, tag, outcome, reason, pr)
    e["reported"] = key

def required_names(cfg, slug):
    base = coo_config.opt(cfg, "merge.base_branch", "main")
    r = coo_lib.sh(["gh", "api", f"repos/{slug}/branches/{base}/protection"])
    if r.returncode == 0:
        try: ctx = [c for c in json.loads(r.stdout)["required_status_checks"]["contexts"] if c]
        except (ValueError, KeyError, TypeError): ctx = []
        if ctx: return ctx
    return list(coo_config.opt(cfg, "checks.required_fallback", []))

def plan(issues, open_prs, merged_prs, workers, free, per_run, sens_numbers, sens_live, sens_cap, trust, required=None):
    """Pure selection logic. Returns (issue numbers to launch, skip reasons). `trust(issue)` gates who may drive an agent.
    When `required` is given, an open PR counts as taken only when it passes the finished-job check."""
    busy = {int(m.group(1)) for t in workers for m in [re.search(r"\bissue(\d+)(?!\d)", t)] if m}
    taken = coo_lib.referenced_numbers(merged_prs)
    by = {i["number"]: i for i in issues}
    for p in open_prs:
        refs = coo_lib.pr_references(p)
        if required is None: taken |= refs; continue
        for n in refs:
            issue = by.get(n)
            if issue is not None and pr_state(p, issue, required)[0]: taken.add(n)
    out, why = [], {}
    for i in sorted(issues, key=lambda i: i["number"]):
        n = i["number"]; names = {l["name"] for l in i.get("labels", [])}
        if "pull_request" in i: continue
        if "ready-for-author" not in names or names & SKIP: why[n] = "label"; continue
        if not trust(i): why[n] = "untrusted author"; continue
        if n in busy: why[n] = "live worker"; continue
        if n in taken: why[n] = "open or merged PR"; continue
        if n in sens_numbers:
            if sens_live >= sens_cap: why[n] = "sensitive cap"; continue
            sens_live += 1
        if len(out) >= min(free, per_run): break
        out.append(n)
    return out, why

def log_empty_ready(repo, issues, log):
    if issues is not None and not issues:
        log(f"[{repo}] no ready-for-author issues found; just created? run again in 10 seconds")

def retry_pass(cfg, repo, slug, workers, open_prs, merged_prs, log, trust, required=()):
    """Observe finished author runs and retry lane-claimed issues whose author ended without a passing PR.
    A failing or empty PR is not taken: it gets up to 2 continuation runs, then lane-failed and a note."""
    work = os.path.join(cfg["site"]["state_dir"], repo, "work"); sp = os.path.join(cfg["site"]["state_dir"], f"autofill-state-{repo}.json")
    try: st = json.load(open(sp))
    except Exception: st = {}
    merged = coo_lib.referenced_numbers(merged_prs)
    open_by_issue = {}
    for p in open_prs:
        for n in coo_lib.pr_references(p): open_by_issue.setdefault(n, []).append(p)
    for i in coo_lib.gh_json(["api", f"repos/{slug}/issues?labels=lane-claimed&state=open&per_page=50"]) or []:
        n = i["number"]; tag = f"issue{n}"; names = {l["name"] for l in i["labels"]}
        base = os.path.join(work, f"{tag}-autofill-prompt.md")
        if "pull_request" in i or n in merged or names & {"lane-failed", "held"} or not trust(i): continue
        if any(tag in t for t in workers) or not os.path.exists(base): continue   # only retry what this autofill launched
        e = st.setdefault(str(n), {"attempts": 1, "t": 0}); lane = lane_for(cfg, i.get("body"))
        prs = open_by_issue.get(n, []); pr = None; fail_reason = None
        if prs:
            ok_pr = None
            for p in prs:
                ok, reason = pr_state(p, i, required)
                if ok: ok_pr = p; break
                if fail_reason is None: fail_reason, pr = reason, p
            if ok_pr is not None:
                record_once(e, f"pr_opened:{ok_pr.get('number')}", cfg, repo, lane, tag, "pr_opened", "", ok_pr.get("number"))
                log(f"#{n}: PR #{ok_pr.get('number')} is finished"); continue
            record_once(e, f"failed:{pr.get('number')}:{e['attempts']}:{fail_reason}", cfg, repo, lane, tag, "failed", fail_reason, pr.get("number"))
            log(f"#{n}: PR #{pr.get('number')} fails finished-job check: {fail_reason}")
        elif branch_changed(cfg, repo, tag):
            fail_reason = "no PR"
            record_once(e, f"failed:none:{e['attempts']}", cfg, repo, lane, tag, "failed", fail_reason)
        else:
            record_once(e, f"no_change:{e['attempts']}", cfg, repo, lane, tag, "no_change", "no changes")
        if e["t"] and time.time() - e["t"] < 600: continue
        if e["attempts"] >= 3:
            coo_lib.sh(["gh", "issue", "edit", str(n), "-R", slug, "--add-label", "lane-failed"])
            why = f"PR #{pr.get('number')} failed the finished-job check ({fail_reason})" if pr is not None else "has no PR"
            coo_lib.note(cfg, repo, f"autofill-failed-{n}.md", f"Autofill ({repo}): #{n} {why} after 3 author runs. Tighten the ticket (allowed_files, expected behaviour, check command), remove lane-failed and lane-claimed, or escalate to the CTO.\n")
            log(f"#{n}: 3 attempts, labelled lane-failed"); continue
        pf = os.path.join(work, f"{tag}-autofill-prompt-r{e['attempts'] + 1}.md")
        coo_lib.atomic_write(pf, open(base).read() + f"\n\nCONTINUATION (attempt {e['attempts'] + 1} of 3): the previous run ended without a PR. Do the work now; choose the most conservative reading that satisfies the issue and say which in the PR body.\n")
        rc, out = coo_lib.spawn(cfg, lane, repo, tag, pf); log(f"#{n}: retry {e['attempts'] + 1} rc={rc}")
        if rc == 0:
            e["attempts"] += 1; e["t"] = time.time()
            coo_ledger.record_author(cfg, repo, f"{cfg['site']['org']}/{tag}", f"{lane}:{repo}:{tag}:r{e['attempts']}")
    coo_lib.atomic_write(sp, json.dumps(st))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--fixture")
    a = ap.parse_args(); cfg = coo_config.load(); repo = a.repo; slug = coo_config.slug(cfg, repo)
    caps = coo_config.caps(cfg, repo); log = coo_lib.logger(cfg, f"autofill-{repo}", a.dry_run)
    coo_config.guard(cfg, "coo-autofill", a.dry_run); trust = coo_lib.trust_fn(cfg)
    lanes = {cfg["lanes"]["author_lane"], cfg["lanes"]["author_lane_big"]}
    if a.dry_run and not a.fixture:
        log(f"[{repo}] plan: caps={caps}; would list workers, fetch ready-for-author issues, skip busy/PR-referenced, launch up to {caps['author_per_run']}"); return
    if a.fixture:
        fx = json.load(open(a.fixture)); workers = fx.get("workers", []); issues = fx.get("issues", [])
        open_prs, merged_prs = fx.get("open_prs", []), fx.get("merged_prs", [])
        required = fx.get("required", list(coo_config.opt(cfg, "checks.required_fallback", [])))
    else:
        workers = coo_lib.live_workers(cfg)
        if workers is None: log("worker list failed; aborting run"); return
        issues = coo_lib.gh_json(["api", f"repos/{slug}/issues?labels=ready-for-author&state=open&per_page=50&direction=asc"])
        if issues is None:
            log("ready-for-author issue list failed; aborting run")
            return
        pl = lambda st: coo_lib.gh_json(["pr", "list", "-R", slug, "--state", st, "--limit", "200", "--json", "number,headRefName,title,body,files,changedFiles,statusCheckRollup"])
        open_prs, merged_prs = pl("open"), pl("merged")
        if open_prs is None: log("PR list failed; fail closed, no launches"); return
        merged_prs = merged_prs or []
        required = required_names(cfg, slug)
    log_empty_ready(repo, issues, log)
    live = coo_lib.live_for(workers, lanes, repo); free = caps["author_live"] - len(live)
    if a.fixture: sens = set(fx.get("sensitive", []))
    else: sens = {i["number"] for lb in ("tier-c", "security") for i in (coo_lib.gh_json(["api", f"repos/{slug}/issues?labels={lb}&state=open&per_page=100"]) or [])}
    sens_live = sum(1 for t in live if (m := re.search(r"issue(\d+)", t)) and int(m.group(1)) in sens)
    todo, why = plan(issues, open_prs, merged_prs, workers, free, caps["author_per_run"], sens, sens_live, caps["sensitive_live"], trust, required)
    log(f"[{repo}] live={len(live)} free={free} ready={len(issues)} launch={todo} skipped={why}")
    if a.dry_run: return
    retry_pass(cfg, repo, slug, workers, open_prs, merged_prs, log, trust, required)
    if free <= 0: return
    state_dir = os.path.join(cfg["site"]["state_dir"], repo, "work"); os.makedirs(state_dir, exist_ok=True)
    by = {i["number"]: i for i in issues}
    for n in todo:
        i = by[n]; tag = f"issue{n}"; pf = os.path.join(state_dir, f"{tag}-autofill-prompt.md")
        coo_lib.atomic_write(pf, PROMPT.format(repo=repo, n=n, title=coo_lib.redact(i["title"]), body=coo_lib.redact(i.get("body")), branch=f"{cfg['site']['org']}/{tag}",
                                           gate="the repo's own CI gate per its AGENTS.md or README"))
        lane = lane_for(cfg, i.get("body"))
        rc, out = coo_lib.spawn(cfg, lane, repo, tag, pf); log(f"#{n} [{lane}]: rc={rc} {out}")
        if rc == 4: continue   # stale branch on one issue must not stop the others
        if rc != 0: break
        coo_lib.sh(["gh", "issue", "edit", str(n), "-R", slug, "--add-label", "lane-claimed"])
        coo_ledger.record_author(cfg, repo, f"{cfg['site']['org']}/{tag}", f"{lane}:{repo}:{tag}")

if __name__ == "__main__": main()
