#!/usr/bin/env python3
"""Review tier classifier. classify(paths, repo_globs=()) -> (tier, reasons).

Tier C: migrations, auth/RLS, money, legal, secrets, CI workflows, deploy config,
        dependency manifests, workflow gate code, plus any configured repo glob.
Tier A: 1 to 3 paths, every one docs or tests, no tier C match.
Tier B: everything else. If unsure, tier up. The tier is computed from diff paths, never set by hand.
"""
import fnmatch, os, re

SEG_AUTH   = {"auth", "rls", "policy"}
SEG_MONEY  = {"stripe", "billing", "payment", "payments", "price", "pricing", "invoice", "money"}
SEG_LEGAL  = {"legal", "privacy", "terms", "license", "licence"}
SECRET_SUB = ("secret", "credential", "token", ".pem", ".key")
DEPLOY     = {"netlify.toml", "wrangler.toml", "dockerfile", "docker-compose.yml", "_headers", "_redirects"}
MANIFEST   = re.compile(r"^(package\.json|package-lock\.json|requirements.*\.txt|pyproject\.toml|go\.mod|go\.sum|cargo\.toml)$", re.I)
GATE_CODE  = {"tools/tier.py", "tools/coo-ship.sh", "tools/coo_config.py", "tools/spec.py", "tools/coo_ledger.py",
              "tools/coo-verdict.py", "tools/coo-allowed-files.py", "tools/coo-ci.py", "tools/coo-lint-repo.py"}
CODE_EXT   = (".mjs", ".js", ".cjs", ".ts", ".py", ".sh")

def _norm(p):
    p = p.strip()
    return p[2:] if p.startswith("./") else p

def _is_test(p):
    b = os.path.basename(p)
    return (p.startswith(("tests/", "test/")) or "/__tests__/" in "/" + p or b.startswith("test_")
            or b.endswith("_test.py") or ".test." in b or ".spec." in b)

def _is_doc(p):
    if p.endswith(CODE_EXT) and p.startswith("docs/"):
        return False  # executable code under docs/ is code
    b = os.path.basename(p).lower()
    return p.endswith((".md", ".mdx", ".txt")) or p.startswith("docs/") or b.startswith("readme")

def _c_reason(p, repo_globs):
    low = p.lower()
    segs = re.split(r"[/]", low)
    stems = {os.path.splitext(s)[0] for s in segs} | set(segs)
    b = os.path.basename(low)
    if low.startswith(("migrations/", "db/migrations/")) or "/migrations/" in "/" + low or low.endswith(".sql"):
        return "migration or SQL"
    if stems & SEG_AUTH:  return "auth or access policy"
    if stems & SEG_MONEY: return "money"
    if stems & SEG_LEGAL: return "legal"
    if b == ".env" or b.startswith(".env.") or any(s in b for s in SECRET_SUB): return "secrets"
    if low.startswith((".github/", ".circleci/")): return "workflow, CI or repo policy"
    if low in GATE_CODE: return "workflow gate code"
    if b in DEPLOY: return "deploy config"
    if MANIFEST.match(b): return "dependency manifest"
    for g in repo_globs:
        if fnmatch.fnmatch(low, g.lower()) or (g.endswith("/**") and low.startswith(g[:-2].lower())):
            return "repo-specific tier C path"
    return None

def classify(paths, repo_globs=()):
    paths = [_norm(p) for p in paths if p and p.strip()]
    reasons = []
    for p in paths:
        r = _c_reason(p, repo_globs)
        if r: reasons.append(f"{p}: {r}")
    if reasons:
        return "C", reasons
    if 1 <= len(paths) <= 3 and all(_is_doc(p) or _is_test(p) for p in paths):
        return "A", ["docs or tests only, at most 3 files"]
    return "B", ["normal code"]

if __name__ == "__main__":
    import sys
    import json
    args = sys.argv[1:]
    repo_globs = ()
    if args[:1] == ["--repo-globs-json"]:
        if len(args) < 2:
            sys.exit(1)
        try:
            repo_globs = json.loads(args[1])
            if not isinstance(repo_globs, list) or not all(isinstance(g, str) for g in repo_globs):
                raise ValueError
        except (ValueError, TypeError):
            sys.exit(1)
        args = args[2:]
    t, why = classify(args or [l.strip() for l in sys.stdin], repo_globs=repo_globs)
    print(t); [print("  " + w) for w in why]
