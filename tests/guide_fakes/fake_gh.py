#!/usr/bin/env python3
"""Small fake gh for the getting-started guide test. It keeps one repo in a JSON state file."""
import json
import os
import pathlib
import re
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

STATE = pathlib.Path(os.environ["GETTING_STARTED_FAKE_STATE"])
REMOTES = pathlib.Path(os.environ["GETTING_STARTED_FAKE_REMOTES"])


def load():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {
        "owner": "example-owner",
        "repo": "coo-practice",
        "bare_path": "",
        "issues": {},
        "prs": {},
        "labels": [],
        "protection": None,
        "statuses": {},
    }


def save(data):
    tmp = STATE.with_name(STATE.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(STATE)


def git(args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def fail(message, code=1):
    print(message, file=sys.stderr)
    return code


def take(args, names, default=None):
    for index, arg in enumerate(args):
        for name in names:
            if arg == name and index + 1 < len(args):
                return args[index + 1]
            if arg.startswith(name + "="):
                return arg.split("=", 1)[1]
    return default


def take_all(args, names):
    values = []
    for index, arg in enumerate(args):
        for name in names:
            if arg == name and index + 1 < len(args):
                values.append(args[index + 1])
            elif arg.startswith(name + "="):
                values.append(arg.split("=", 1)[1])
    return values


def has(args, *names):
    return any(arg in names for arg in args)


def repo_slug(data, args):
    slug = take(args, ["--repo", "-R"])
    return slug or f"{data['owner']}/{data['repo']}"


def pr_json(data, pr):
    return {
        "number": pr["number"],
        "title": pr["title"],
        "body": pr["body"],
        "state": pr.get("state", "OPEN"),
        "merged": bool(pr.get("merged")),
        "headRefName": pr["headRefName"],
        "headRefOid": pr["headRefOid"],
        "baseRefName": pr["baseRefName"],
        "baseRefOid": pr.get("baseRefOid", ""),
        "changedFiles": pr.get("changedFiles", len(pr.get("files", []))),
        "files": [{"path": path} for path in pr.get("files", [])],
        "mergeStateStatus": pr.get("mergeStateStatus", "CLEAN"),
        "mergeable": pr.get("mergeable", "MERGEABLE"),
        "statusCheckRollup": list(data.get("statuses", {}).get(pr["headRefOid"], [])),
        "head": {"ref": pr["headRefName"], "sha": pr["headRefOid"],
                 "repo": {"full_name": f"{data['owner']}/{data['repo']}"}},
        "base": {"ref": pr["baseRefName"], "sha": pr.get("baseRefOid", "")},
    }


def jq_value(obj, expression):
    expr = expression.strip()
    if expr.startswith("."):
        expr = expr[1:]
    current = obj
    for part in expr.split("."):
        if not part:
            continue
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def show_json(value, jq):
    if jq is None:
        print(json.dumps(value))
        return
    selected = jq_value(value, jq)
    if isinstance(selected, (dict, list)):
        print(json.dumps(selected))
    elif isinstance(selected, bool):
        print("true" if selected else "false")
    elif selected is None:
        print("null")
    else:
        print(selected)


def api(args):
    data = load()
    method = "GET"
    fields = {}
    jq = None
    endpoint = None
    input_source = None
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in ("-X", "--method") and index + 1 < len(args):
            method = args[index + 1]
            index += 2
        elif arg.startswith("-X") and len(arg) > 2:
            method = arg[2:]
            index += 1
        elif arg in ("-f", "--field", "-F") and index + 1 < len(args):
            key, value = args[index + 1].split("=", 1)
            fields[key] = value
            index += 2
        elif arg in ("--jq", "-q") and index + 1 < len(args):
            jq = args[index + 1]
            index += 2
        elif arg == "--input" and index + 1 < len(args):
            input_source = args[index + 1]
            index += 2
        elif arg in ("--paginate", "--silent"):
            index += 1
        elif arg.startswith("--"):
            index += 1
        elif endpoint is None:
            endpoint = arg
            index += 1
        else:
            index += 1
    if not endpoint:
        return fail("fake gh api: missing endpoint")
    if endpoint == "user":
        show_json({"login": data["owner"]}, jq)
        return 0
    split = urlsplit(endpoint)
    path = split.path
    if not path.startswith("repos/"):
        return fail(f"fake gh api: unsupported endpoint {endpoint}")
    parts = path.split("/")
    if len(parts) < 4:
        return fail(f"fake gh api: bad endpoint {endpoint}")
    resource = parts[3:]
    if resource[0] == "branches" and len(resource) >= 3 and resource[2] == "protection":
        if method.upper() == "PUT":
            if input_source == "-":
                try:
                    body = json.loads(sys.stdin.read())
                except ValueError:
                    return fail("fake gh api: invalid JSON input")
            else:
                body = fields
            data["protection"] = body
            save(data)
            print(json.dumps(body))
            return 0
        if data.get("protection") is None:
            return fail("Not Found", 1)
        print(json.dumps(data["protection"]))
        return 0
    if resource[0] == "issues" and len(resource) == 1:
        query = parse_qs(split.query)
        wanted_labels = set()
        for value in query.get("labels", []):
            wanted_labels.update(part.strip() for part in value.split(",") if part.strip())
        state_filter = (query.get("state") or ["open"])[0]
        issues = []
        for number in sorted(data["issues"], key=int):
            issue = data["issues"][number]
            names = {label["name"] for label in issue.get("labels", [])}
            if state_filter != "all" and issue.get("state", "open") != state_filter:
                continue
            if wanted_labels and not wanted_labels <= names:
                continue
            issues.append(issue)
        print(json.dumps(issues))
        return 0
    if resource[0] == "issues" and len(resource) >= 2:
        number = resource[1]
        issue = data["issues"].get(number)
        if issue is None:
            return fail("Not Found", 1)
        print(json.dumps(issue))
        return 0
    if resource[0] == "statuses" and len(resource) >= 2:
        sha = resource[1]
        status = {
            "name": fields.get("context", "coo-check"),
            "conclusion": fields.get("state", "pending").upper(),
            "state": fields.get("state", "pending").upper(),
            "description": fields.get("description", ""),
        }
        data.setdefault("statuses", {}).setdefault(sha, []).append(status)
        save(data)
        show_json({"state": fields.get("state", "pending")}, jq)
        return 0
    if resource[0] == "pulls" and len(resource) == 2:
        number = resource[1]
        pr = data["prs"].get(number)
        if pr is None:
            return fail("Not Found", 1)
        print(json.dumps(pr_json(data, pr)))
        return 0
    if resource[0] == "pulls" and len(resource) >= 3 and resource[2] == "files":
        number = resource[1]
        pr = data["prs"].get(number)
        if pr is None:
            return fail("Not Found", 1)
        files = pr.get("files", [])
        if jq and ".filename" in jq:
            for path in files:
                print(path)
        else:
            print(json.dumps([{"filename": path} for path in files]))
        return 0
    if resource[0] == "pulls" and len(resource) >= 3 and resource[2] == "merge" and method.upper() == "PUT":
        number = resource[1]
        pr = data["prs"].get(number)
        if pr is None:
            return fail("Not Found", 1)
        if fields.get("sha") != pr["headRefOid"]:
            return fail("Head branch was modified", 1)
        pr["merged"] = True
        pr["state"] = "MERGED"
        bare = data.get("bare_path")
        if bare:
            git(["--git-dir", bare, "update-ref", "refs/heads/main", pr["headRefOid"]])
        text = (pr.get("body") or "") + " " + (pr.get("title") or "")
        for match in re.finditer(r"(?i)(?:closes|fixes|resolves)\s+#(\d+)", text):
            issue = data["issues"].get(match.group(1))
            if issue:
                issue["state"] = "closed"
        save(data)
        if jq and ".merged" in jq and ".sha" in jq:
            print("true")
            print(pr["headRefOid"])
        else:
            print(json.dumps({"merged": True, "sha": pr["headRefOid"], "message": "merged"}))
        return 0
    return fail(f"fake gh api: unsupported {method} {endpoint}")


def repo(args):
    data = load()
    if args and args[0] == "view":
        slug = args[1]
        permission = "ADMIN"
        jq = take(args, ["-q", "--jq"])
        if has(args, "--json"):
            show_json({"viewerPermission": permission, "nameWithOwner": slug}, jq)
        else:
            print(slug)
        return 0
    if args and args[0] == "create":
        slug = args[1]
        owner, name = slug.split("/", 1)
        source = pathlib.Path(take(args, ["--source"], ".")).resolve()
        remote = take(args, ["--remote"], "origin")
        REMOTES.mkdir(parents=True, exist_ok=True)
        bare = REMOTES / f"{name}.git"
        init = git(["init", "--bare", str(bare)])
        if init.returncode:
            return fail(init.stderr)
        git(["--git-dir", str(bare), "symbolic-ref", "HEAD", "refs/heads/main"])
        added = git(["-C", str(source), "remote", "add", remote, f"https://github.com/{slug}.git"])
        if added.returncode:
            return fail(added.stderr)
        pushed = git(["-C", str(source), "push", "-u", remote, "main"])
        if pushed.returncode:
            return fail(pushed.stderr)
        data.update({"owner": owner, "repo": name, "bare_path": str(bare)})
        save(data)
        print(f"https://github.com/{slug}")
        return 0
    return fail("fake gh repo: unsupported command")


def label(args):
    data = load()
    if args and args[0] == "create":
        name = args[1]
        if name not in data["labels"]:
            data["labels"].append(name)
        save(data)
        return 0
    if args and args[0] == "list":
        if has(args, "--json"):
            print(json.dumps([{"name": name} for name in data["labels"]]))
        else:
            for name in data["labels"]:
                print(name)
        return 0
    return fail("fake gh label: unsupported command")


def issue(args):
    data = load()
    if args and args[0] == "create":
        title = take(args, ["--title"], "")
        body_file = take(args, ["--body-file"])
        body = pathlib.Path(body_file).read_text(encoding="utf-8") if body_file else take(args, ["--body"], "")
        labels = [{"name": name} for name in take_all(args, ["--label"])]
        number = max([int(n) for n in data["issues"]] + [0]) + 1
        text = str(number)
        data["issues"][text] = {
            "number": number,
            "title": title,
            "body": body,
            "labels": labels,
            "author_association": "OWNER",
            "state": "open",
        }
        save(data)
        slug = repo_slug(data, args)
        print(f"https://github.com/{slug}/issues/{number}")
        return 0
    if args and args[0] == "edit":
        number = args[1]
        issue_obj = data["issues"].get(number)
        if issue_obj is None:
            return fail("Not Found", 1)
        names = {label["name"] for label in issue_obj.get("labels", [])}
        for label in take_all(args, ["--add-label"]):
            if label not in names:
                issue_obj["labels"].append({"name": label})
                names.add(label)
        for label in take_all(args, ["--remove-label"]):
            issue_obj["labels"] = [item for item in issue_obj.get("labels", []) if item["name"] != label]
        save(data)
        return 0
    return fail("fake gh issue: unsupported command")


def pr_view(data, args):
    number = args[1]
    pr = data["prs"].get(number)
    if pr is None:
        return fail("Not Found", 1)
    full = pr_json(data, pr)
    jq = take(args, ["-q", "--jq"])
    fields = take(args, ["--json"])
    if fields:
        value = {name: full.get(name) for name in fields.split(",")}
    else:
        value = full
    show_json(value, jq)
    return 0


def pr_list(data, args):
    state = take(args, ["--state"], "open")
    fields = take(args, ["--json"])
    items = []
    for number in sorted(data["prs"], key=int):
        pr = data["prs"][number]
        full = pr_json(data, pr)
        if state == "open" and pr.get("state", "OPEN") != "OPEN":
            continue
        if state == "merged" and not pr.get("merged"):
            continue
        if state == "closed" and not pr.get("merged") and pr.get("state", "OPEN") != "CLOSED":
            continue
        if fields:
            items.append({name: full.get(name) for name in fields.split(",")})
        else:
            items.append(full)
    if fields:
        print(json.dumps(items))
    else:
        for item in items:
            print(f"{item['number']}\t{item['title']}\t{item['headRefName']}\t{item['state']}")
    return 0


def pr_create(data, args):
    title = take(args, ["--title"], "")
    body = take(args, ["--body"], "")
    base = take(args, ["--base"], "main")
    head_ref = take(args, ["--head"])
    if not head_ref:
        result = git(["branch", "--show-current"])
        head_ref = result.stdout.strip()
    head = git(["rev-parse", "HEAD"]).stdout.strip()
    diff = git(["diff", "--name-only", f"origin/{base}...HEAD"])
    if diff.returncode:
        diff = git(["diff", "--name-only", "HEAD~1...HEAD"])
    files = [line.strip() for line in diff.stdout.splitlines() if line.strip()]
    base_result = git(["rev-parse", f"origin/{base}"])
    number = max([int(n) for n in data["prs"]] + [0]) + 1
    slug = f"{data['owner']}/{data['repo']}"
    pr = {
        "number": number,
        "title": title,
        "body": body,
        "state": "OPEN",
        "merged": False,
        "headRefName": head_ref,
        "headRefOid": head,
        "baseRefName": base,
        "baseRefOid": base_result.stdout.strip() if base_result.returncode == 0 else "",
        "files": files,
        "changedFiles": len(files),
        "labels": [],
    }
    data["prs"][str(number)] = pr
    save(data)
    bare = data.get("bare_path")
    if bare:
        updated = git(["--git-dir", bare, "update-ref", f"refs/pull/{number}/head", head])
        if updated.returncode:
            return fail(updated.stderr)
    print(f"https://github.com/{slug}/pull/{number}")
    return 0


def pr_checks(data, args):
    if not args or not args[0].isdigit():
        return fail("fake gh pr checks: PR number required")
    number = args[0]
    pr = data["prs"].get(number)
    if pr is None:
        return fail("Not Found", 1)
    statuses = data.get("statuses", {}).get(pr["headRefOid"], [])
    if not statuses:
        print(f"no checks reported on the '{pr['headRefName']}' branch")
        return 8
    for status in statuses:
        state = str(status.get("state", "PENDING")).lower()
        result = "pass" if state == "success" else ("fail" if state in ("failure", "error") else "pending")
        print(f"{status.get('name', 'coo-check')}\t{result}\t{status.get('target_url', '')}")
    return 0


def pr(args):
    data = load()
    if not args:
        return fail("fake gh pr: missing command")
    if args[0] == "view":
        return pr_view(data, args)
    if args[0] == "list":
        return pr_list(data, args)
    if args[0] == "create":
        return pr_create(data, args)
    if args[0] == "checks":
        return pr_checks(data, args[1:])
    return fail("fake gh pr: unsupported command")


def main():
    args = sys.argv[1:]
    if not args:
        return fail("fake gh: missing command")
    if args[0] in ("--version", "version"):
        print("gh version 2.0.0-fake")
        return 0
    if args[0] == "auth" and len(args) > 1 and args[1] == "status":
        print("Logged in to github.com as example-owner")
        return 0
    if args[0] == "api":
        return api(args[1:])
    if args[0] == "repo":
        return repo(args[1:])
    if args[0] == "label":
        return label(args[1:])
    if args[0] == "issue":
        return issue(args[1:])
    if args[0] == "pr":
        return pr(args[1:])
    return fail(f"fake gh: unsupported command {args[0]}")


if __name__ == "__main__":
    raise SystemExit(main())
