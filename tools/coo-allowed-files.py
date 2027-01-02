#!/usr/bin/env python3
"""coo-allowed-files.py [--finished-job] REPO PR : compare a PR's changed files with the allowed_files of the ticket it closes.
Exit 0 = inside, 5 = files outside allowed_files, 3 = cannot verify: no ticket, no valid spec, ticket author untrusted
(coo_lib.trusted), or the file list is truncated (fewer files listed than changedFiles), 4 = no changed files,
6 = required checks are not green (--finished-job, using coo_lib.finished_job; when no required list is known, checks
whose names end with checks.advisory_suffix are ignored, as in coo-ci.py)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_lib, spec

def gh(*a):
    r = coo_lib.sh(["gh", *a])
    if r.returncode != 0:
        sys.exit((r.stderr or "coo-allowed-files: gh command failed").splitlines()[0])
    return r.stdout

def evaluate(pr, issue_for, trust, required=None, advisory_suffix=""):
    """Pure core. issue_for(number) -> issue dict. Returns (rc, message).
    When `required` is a list (even empty), the shared finished_job check also refuses non-green required checks.
    With no required list, rollup entries ending in `advisory_suffix` are ignored before that check."""
    files = pr.get("files") or []
    changed = pr.get("changedFiles")
    if not isinstance(changed, int) or isinstance(changed, bool) or len(files) < changed:
        return 3, f"file list truncated ({len(files)} of {pr.get('changedFiles')}): cannot verify"
    if changed < 1 or not files:
        return 4, "no changed files in PR; refusing an empty diff"
    m = re.search(r"(?i)(?:closes|fixes|resolves)\s+#(\d+)", (pr.get("body") or "") + " " + (pr.get("title") or ""))
    if not m: return 3, "no linked ticket"
    issue = issue_for(m.group(1)) or {}
    if not trust({"author_association": issue.get("authorAssociation"), "labels": issue.get("labels") or []}):
        return 3, f"ticket #{m.group(1)} was not written or approved by a trusted author"
    s, err = spec.parse_spec(issue.get("body"))
    if not s: return 3, f"ticket #{m.group(1)} has no valid spec ({err})"
    if required is not None:
        if not required and advisory_suffix:
            rollup = [c for c in (pr.get("statusCheckRollup") or [])
                      if isinstance(c, dict) and not (c.get("name") or c.get("context") or "").endswith(advisory_suffix)]
            pr = {**pr, "statusCheckRollup": rollup}
        ok, reason = coo_lib.finished_job(pr, s, required)
        if not ok:
            if reason.startswith("outside allowed_files: "):
                return 5, "OUTSIDE " + reason[len("outside allowed_files: "):]
            if reason.startswith("checks not green: "):
                return 6, "checks not green: " + reason[len("checks not green: "):]
            return 4, reason
    extra = [f["path"] for f in files if not spec.allowed(f["path"], s["files"])]
    if extra: return 5, "OUTSIDE " + ", ".join(extra[:8])
    return 0, f"ok ({len(files)} files inside ticket #{m.group(1)})"

def required_names(cfg, slug):
    """Required check names from branch protection of the base branch, else checks.required_fallback."""
    base = coo_config.opt(cfg, "merge.base_branch", "main")
    r = coo_lib.sh(["gh", "api", f"repos/{slug}/branches/{base}/protection"])
    if r.returncode == 127:
        sys.exit((r.stderr or "coo-allowed-files: gh command failed").splitlines()[0])
    if r.returncode != 0:
        return list(coo_config.opt(cfg, "checks.required_fallback", []))
    try: ctx = [c for c in json.loads(r.stdout)["required_status_checks"]["contexts"] if c]
    except (ValueError, KeyError, TypeError): ctx = []
    return ctx or list(coo_config.opt(cfg, "checks.required_fallback", []))

def main():
    args = sys.argv[1:]; finished = False
    if args and args[0] == "--finished-job": finished = True; args = args[1:]
    repo, pr = args[0], args[1]; cfg = coo_config.load(); slug = coo_config.slug(cfg, repo)
    v = json.loads(gh("pr", "view", pr, "-R", slug, "--json", "body,title,files,changedFiles") or "{}")
    required = None
    if finished:
        roll = json.loads(gh("pr", "view", pr, "-R", slug, "--json", "statusCheckRollup") or "{}")
        v["statusCheckRollup"] = roll.get("statusCheckRollup")
        required = required_names(cfg, slug)
    # gh api issue lookup is centralized in coo_lib.gh_rest_author for consistent REST field mapping.
    rc, msg = evaluate(v, lambda n: coo_lib.gh_rest_author(slug, n), coo_lib.trust_fn(cfg), required,
                       coo_config.opt(cfg, "checks.advisory_suffix", ""))
    print("allowed-files: " + msg); sys.exit(rc)

if __name__ == "__main__": main()
