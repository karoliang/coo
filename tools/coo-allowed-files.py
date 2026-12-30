#!/usr/bin/env python3
"""coo-allowed-files.py REPO PR : compare a PR's changed files with the allowed_files of the ticket it closes.
Exit 0 = inside, 5 = files outside allowed_files, 3 = cannot verify: no ticket, no valid spec, ticket author untrusted
(coo_lib.trusted), or the file list is truncated (fewer files listed than changedFiles)."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import coo_config, coo_lib, spec

def gh(*a):
    r = coo_lib.sh(["gh", *a])
    if r.returncode != 0:
        sys.exit((r.stderr or "coo-allowed-files: gh command failed").splitlines()[0])
    return r.stdout

def evaluate(pr, issue_for, trust):
    """Pure core. issue_for(number) -> issue dict. Returns (rc, message)."""
    files = pr.get("files") or []
    if not isinstance(pr.get("changedFiles"), int) or len(files) < pr["changedFiles"]:
        return 3, f"file list truncated ({len(files)} of {pr.get('changedFiles')}): cannot verify"
    m = re.search(r"(?i)(?:closes|fixes|resolves)\s+#(\d+)", (pr.get("body") or "") + " " + (pr.get("title") or ""))
    if not m: return 3, "no linked ticket"
    issue = issue_for(m.group(1)) or {}
    if not trust({"author_association": issue.get("authorAssociation"), "labels": issue.get("labels") or []}):
        return 3, f"ticket #{m.group(1)} was not written or approved by a trusted author"
    s, err = spec.parse_spec(issue.get("body"))
    if not s: return 3, f"ticket #{m.group(1)} has no valid spec ({err})"
    extra = [f["path"] for f in files if not spec.allowed(f["path"], s["files"])]
    if extra: return 5, "OUTSIDE " + ", ".join(extra[:8])
    return 0, f"ok ({len(files)} files inside ticket #{m.group(1)})"

def main():
    repo, pr = sys.argv[1], sys.argv[2]; cfg = coo_config.load(); slug = coo_config.slug(cfg, repo)
    v = json.loads(gh("pr", "view", pr, "-R", slug, "--json", "body,title,files,changedFiles") or "{}")
    # gh api issue lookup is centralized in coo_lib.gh_rest_author for consistent REST field mapping.
    rc, msg = evaluate(v, lambda n: coo_lib.gh_rest_author(slug, n), coo_lib.trust_fn(cfg))
    print("allowed-files: " + msg); sys.exit(rc)

if __name__ == "__main__": main()
