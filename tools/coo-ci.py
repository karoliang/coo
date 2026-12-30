#!/usr/bin/env python3
"""coo-ci.py REPO PR : exit 0 only when the required checks on the PR head are green.
Required names come from branch protection of the configured base branch, else checks.required_fallback. When a list is known,
ONLY those names count (each must be present and green; extra checks, including ones a PR adds itself, are ignored). With no
list at all, every non-advisory check must be green and at least one must exist. Names are compared in code, never put in a gh
--jq program."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_lib

OK = {"SUCCESS", "SKIPPED", "NEUTRAL"}

def matches(name, req):
    return name == req or name.startswith(req + " (")      # matrix jobs report "name (variant)"

def failing(rollup, advisory_suffix, required=()):
    """Names of required checks that are not green. An empty result means green; nothing countable is itself a failure."""
    rollup = rollup or []
    state = lambda c: (c.get("conclusion") or c.get("state") or "PENDING").upper()
    nm = lambda c: c.get("name") or c.get("context") or ""
    if required:
        bad = []
        for req in required:
            hits = [c for c in rollup if matches(nm(c), req)]
            if not hits: bad.append(f"{req} (missing)")
            bad += [nm(c) for c in hits if state(c) not in OK]
        return bad
    counted = [c for c in rollup if not (advisory_suffix and nm(c).endswith(advisory_suffix))]
    return [nm(c) or "?" for c in counted if state(c) not in OK] if counted else ["no checks reported"]

def required_names(cfg, slug):
    base = coo_config.opt(cfg, "merge.base_branch", "main")
    r = coo_lib.sh(["gh", "api", f"repos/{slug}/branches/{base}/protection"])
    if r.returncode == 127:
        sys.exit((r.stderr or "coo-ci: gh command failed").splitlines()[0])
    if r.returncode != 0:
        return list(coo_config.opt(cfg, "checks.required_fallback", []))
    try: ctx = [c for c in json.loads(r.stdout)["required_status_checks"]["contexts"] if c]
    except (ValueError, KeyError, TypeError): ctx = []
    return ctx or list(coo_config.opt(cfg, "checks.required_fallback", []))

def main():
    repo, pr = sys.argv[1], sys.argv[2]; cfg = coo_config.load(); slug = coo_config.slug(cfg, repo)
    r = coo_lib.sh(["gh", "pr", "view", pr, "-R", slug, "--json", "statusCheckRollup"])
    if r.returncode != 0:
        sys.exit((r.stderr or "coo-ci: gh command failed").splitlines()[0])
    try: rollup = json.loads(r.stdout).get("statusCheckRollup")
    except ValueError: sys.exit("coo-ci: could not read checks")
    bad = failing(rollup, coo_config.opt(cfg, "checks.advisory_suffix", ""), required_names(cfg, slug))
    if bad: print("ci: not green: " + ", ".join(bad[:8])); sys.exit(1)
    print("ci: green")

if __name__ == "__main__": main()
