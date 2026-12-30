#!/usr/bin/env python3
"""Offline gh stand-in for tests/smoke. It never delegates to a real gh."""
import json
import os
import re
import sys
from pathlib import Path

PR_FIELDS = set("additions assignees author autoMergeRequest baseRefName baseRefOid body changedFiles closed closedAt closingIssuesReferences comments commits createdAt deletions files fullDatabaseId headRefName headRefOid headRepository headRepositoryOwner id isCrossRepository isDraft labels latestReviews maintainerCanModify mergeCommit mergeStateStatus mergeable mergedAt mergedBy milestone number potentialMergeCommit projectCards projectItems reactionGroups reviewDecision reviewRequests reviews state statusCheckRollup title updatedAt url".split())
ISSUE_FIELDS = set("assignees author blockedBy blocking body closed closedAt closedByPullRequestsReferences comments createdAt id isPinned issueType labels milestone number parent projectCards projectItems reactionGroups state stateReason subIssues subIssuesSummary title updatedAt url".split())

def checked_fields(args, allowed):
    if "--json" not in args:
        return True
    fields = args[args.index("--json") + 1].split(",")
    unknown = sorted(set(fields) - allowed)
    if unknown:
        print(f'Unknown JSON field: "{unknown[0]}"', file=sys.stderr)
        return False
    return True


def read_state():
    path = Path(os.environ["COO_FAKE_GH_STATE"])
    return path, json.loads(path.read_text())


def save(path, state):
    path.write_text(json.dumps(state, indent=2) + "\n")


def main(args):
    path, st = read_state()
    calls = st.setdefault("calls", [])
    calls.append(args)
    mode = os.getenv("COO_FAKE_GH_FAILURE", "")
    if mode:
        count = int(st.get("failure_count", 0)) + 1
        st["failure_count"] = count
        chosen = ("404", "502", "empty")[(count - 1) % 3] if mode == "rotate" else mode
        save(path, st)
        if chosen == "empty":
            print("gh: empty response (injected)", file=sys.stderr)
            return 1
        print(f"gh: HTTP {chosen}: injected offline failure", file=sys.stderr)
        return 1

    out = None
    if args[:1] == ["api"]:
        tail = args[1:]
        issue_route = next((x for x in tail if x.startswith("repos/") and "/issues/" in x), None)
        pull_route = next((x for x in tail if x.startswith("repos/") and "/pulls/" in x), None)
        if issue_route and "/issues?" not in issue_route:
            n = issue_route.split("/issues/")[-1].split("/")[0]
            issue = st.get("issues_by_number", {}).get(n) or next((x for x in st.get("issues", []) if str(x["number"]) == n), {})
            out = {"body": issue.get("body"), "labels": issue.get("labels", []), "author_association": issue.get("author_association", issue.get("authorAssociation", "OWNER"))}
        elif "-X" in tail and "PUT" in tail:
            route = next((x for x in tail if x.startswith("repos/") and "/pulls/" in x), "")
            n = route.split("/pulls/")[-1].split("/")[0]
            pr = st.setdefault("prs", {}).get(n)
            if pr:
                sha = next((x.split("=", 1)[1] for x in tail if x.startswith("sha=")), "")
                if sha != pr.get("headRefOid"):
                    print("gh: merge sha does not match", file=sys.stderr); return 1
                pr["merged"] = True
                out = {"merged": True, "sha": sha}
                st.setdefault("mutations", []).append({"kind": "merge", "pr": n, "sha": sha})
        elif "/branches/" in " ".join(tail) and "/protection" in " ".join(tail):
            out = st.get("protection")
            if out is None:
                print("gh: HTTP 404: branch protection not found", file=sys.stderr); return 1
            if "--jq" in tail and tail[tail.index("--jq") + 1] == ".required_status_checks.contexts":
                out = (out.get("required_status_checks") or {}).get("contexts", [])
        elif "/pulls/" in " ".join(tail) and "/files" in " ".join(tail):
            n = next((x.split("/pulls/")[-1].split("/")[0] for x in tail if "/pulls/" in x), "")
            out = [{"filename": x.get("filename", x.get("path", ""))} for x in st.get("prs", {}).get(n, {}).get("files", [])]
            if "--jq" in tail and tail[tail.index("--jq") + 1] == ".[ ].filename":
                out = [x["filename"] for x in out]
            elif "--jq" in tail and tail[tail.index("--jq") + 1] == ".[].filename":
                print("\n".join(x["filename"] for x in out))
                save(path, st)
                return 0
        elif pull_route and re.fullmatch(r"repos/[^/]+/[^/]+/pulls/\d+", pull_route):
            n = pull_route.rsplit("/", 1)[1]
            pr = st.get("prs", {}).get(n)
            if pr:
                out = {"head": {"sha": pr["headRefOid"], "ref": pr["headRefName"], "repo": {"full_name": pr.get("headRepo", "example-org/product")}}, "base": {"ref": pr.get("baseRefName", "main")},
                       "body": pr.get("body"), "labels": pr.get("labels", []), "author_association": pr.get("author_association", "OWNER")}
        elif "/issues?" in " ".join(tail):
            out = st.get("issues", [])
            if "labels=lane-claimed" in " ".join(tail): out = [i for i in out if "lane-claimed" in [x["name"] for x in i.get("labels", [])]]
            if "--paginate" in tail: out = [out]
        else:
            out = {}
    elif args[:2] == ["issue", "view"]:
        if not checked_fields(args, ISSUE_FIELDS): return 1
        n = args[2]; issue = st.get("issues_by_number", {}).get(n) or next((x for x in st.get("issues", []) if str(x["number"]) == n), {})
        if "author_association" in issue:
            issue = dict(issue, authorAssociation=issue["author_association"])
        out = issue
    elif args[:2] == ["issue", "edit"]:
        n = args[2]; issue = st.setdefault("issues_by_number", {}).setdefault(n, next((x for x in st.get("issues", []) if str(x["number"]) == n), {"number": int(n), "labels": []}))
        if "--body-file" in args: issue["body"] = Path(args[args.index("--body-file") + 1]).read_text()
        if "--add-label" in args:
            label = args[args.index("--add-label") + 1]
            if label not in [x["name"] for x in issue.setdefault("labels", [])]: issue["labels"].append({"name": label})
        st.setdefault("mutations", []).append({"kind": "issue-edit", "issue": n})
        for original in st.get("issues", []):
            if str(original.get("number")) == n:
                original.update(issue)
    elif args[:2] == ["issue", "comment"]:
        n = args[2]; body = Path(args[args.index("--body-file") + 1]).read_text()
        st.setdefault("comments", []).append({"issue": n, "body": body}); st.setdefault("mutations", []).append({"kind": "comment", "issue": n})
    elif args[:2] == ["pr", "list"]:
        if not checked_fields(args, PR_FIELDS): return 1
        state = args[args.index("--state") + 1] if "--state" in args else "open"
        out = [p for p in st.get("prs", {}).values() if ("merged" if p.get("merged") else "open") == state]
    elif args[:2] == ["pr", "view"]:
        if not checked_fields(args, PR_FIELDS): return 1
        n = args[2]; out = st.get("prs", {}).get(n, {})
    elif args[:2] == ["pr", "create"]:
        branch = args[args.index("--head") + 1] if "--head" in args else next((x.split("=", 1)[1] for x in args if x.startswith("--head=")), "example-org/issue1")
        title = args[args.index("--title") + 1] if "--title" in args else "Smoke PR"
        body = args[args.index("--body") + 1] if "--body" in args else "Closes #1"
        n = str(max([int(x) for x in st.get("prs", {})] + [0]) + 1)
        pr = {"number": int(n), "headRefName": branch, "headRefOid": "", "title": title, "body": body, "files": [], "changedFiles": 0, "statusCheckRollup": [], "headRepo": "example-org/product", "baseRefName": "main", "isCrossRepository": False, "authorAssociation": "OWNER"}
        st.setdefault("prs", {})[n] = pr; st.setdefault("mutations", []).append({"kind": "pr-create", "pr": n}); out = {"number": int(n)}
    elif args[:1] == ["label"]:
        out = {}
    if out is not None:
        print(json.dumps(out) if not isinstance(out, str) else out)
    save(path, st)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
