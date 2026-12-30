#!/usr/bin/env python3
"""Read-only setup check for coo. Prints one OK or FAIL line per check.

FAIL lines include a repair action. The doctor never writes files, never changes
GitHub state, and never prints a token or an environment variable value.
"""
import argparse
import json
import pathlib
import re
import runpy
import shlex
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
OK_PERMISSIONS = {"ADMIN", "MAINTAIN", "WRITE"}


def run(argv, timeout=20, input_text=None):
    try:
        return subprocess.run(
            argv,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        return None
    except (OSError, subprocess.TimeoutExpired):
        return None


class Checker:
    def __init__(self, argv):
        self.args = argv
        self.ok = 0
        self.failed = 0

    def good(self, name, detail):
        self.ok += 1
        print(f"OK {name}: {detail}")

    def bad(self, name, detail, fix):
        self.failed += 1
        print(f"FAIL {name}: {detail}; fix: {fix}")


def version_check(checker, name, argv, fix):
    result = run(argv)
    if result is None:
        checker.bad(name, "not found or did not start", fix)
        return False
    if result.returncode != 0:
        checker.bad(name, f"exited {result.returncode}", fix)
        return False
    output = (result.stdout or result.stderr or "").strip().splitlines()
    checker.good(name, output[0] if output else "installed")
    return True


def load_config(checker, path):
    try:
        import coo_config
    except SystemExit as exc:
        checker.bad("config", str(exc), "install Python 3.11 or newer, then run coo-init")
        return None
    try:
        cfg = coo_config.load(path)
    except SystemExit as exc:
        checker.bad("config", str(exc), "create coo.toml with python3 tools/coo-init.py")
        return None
    except (OSError, ValueError, KeyError) as exc:
        checker.bad("config", f"cannot read coo.toml ({exc})", "fix coo.toml or run python3 tools/coo-init.py")
        return None
    try:
        org = cfg["site"]["org"]
        repos_root = cfg["site"]["repos_root"]
        names = cfg["repos"]["names"]
        branches = coo_config.opt(cfg, "merge.base_branch", "main")
        if not isinstance(org, str) or not org or not isinstance(repos_root, str) or not repos_root:
            raise KeyError("site")
        if not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names):
            raise KeyError("repos")
        if not isinstance(branches, str) or not branches:
            raise KeyError("base branch")
    except (KeyError, TypeError):
        checker.bad("config", "site.org, site.repos_root, repos.names or merge.base_branch is missing or empty",
                    "set the missing fields in coo.toml")
        return None
    checker.good("config", f"{len(names)} repository setting(s) loaded")
    return cfg


def extract_executable(command):
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    for word in words:
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word):
            continue
        return word
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check the local coo setup. Reads only.")
    parser.add_argument("--config", help="path to coo.toml (default: COO_CONFIG or ./coo.toml)")
    args = parser.parse_args(argv)
    checker = Checker(args)

    if sys.version_info < (3, 11):
        checker.bad("python", f"found {sys.version_info[0]}.{sys.version_info[1]}, need 3.11 or newer",
                    "install Python 3.11 or newer and run doctor with it")
        print(f"doctor: {checker.ok} OK, {checker.failed} need repair")
        return 1
    checker.good("python", f"{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}")

    have_git = version_check(checker, "git", ["git", "--version"], "install git and put it on PATH")
    version_check(checker, "bash", ["bash", "--version"], "install bash and put it on PATH")
    have_gh = version_check(checker, "gh", ["gh", "--version"], "install the GitHub CLI and put it on PATH")

    cfg = load_config(checker, args.config)
    if cfg is None:
        print(f"doctor: {checker.ok} OK, {checker.failed} need repair")
        return 1

    import coo_config
    org = cfg["site"]["org"]
    repos_root = pathlib.Path(cfg["site"]["repos_root"]).expanduser()
    names = list(cfg["repos"]["names"])
    base = coo_config.opt(cfg, "merge.base_branch", "main")

    if have_gh:
        signed_in = run(["gh", "auth", "status"])
        if signed_in is not None and signed_in.returncode == 0:
            checker.good("github sign-in", "authenticated")
        else:
            checker.bad("github sign-in", "not signed in or gh auth status failed", "run gh auth login")

    for name in names:
        slug = f"{org}/{name}"
        if have_gh:
            rights = run(["gh", "repo", "view", slug, "--json", "viewerPermission", "-q", ".viewerPermission"])
            permission = (rights.stdout or "").strip() if rights is not None and rights.returncode == 0 else ""
            if permission in OK_PERMISSIONS:
                checker.good(f"rights {slug}", permission.lower())
            elif permission:
                checker.bad(f"rights {slug}", f"permission {permission.lower()} cannot push or merge",
                            "ask a repository owner for write access")
            else:
                checker.bad(f"rights {slug}", "cannot read repository settings",
                            "check the repository name and run gh auth login")

        clone = repos_root / name
        if not (clone.is_dir() and (clone / ".git").exists()):
            checker.bad(f"clone {name}", f"no git clone at {clone}", f"clone {slug} into {repos_root}")
        elif have_git:
            inside = run(["git", "-C", str(clone), "rev-parse", "--is-inside-work-tree"])
            if inside is None or inside.returncode != 0 or inside.stdout.strip() != "true":
                checker.bad(f"clone {name}", "folder is not a git working tree", f"replace {clone} with a fresh clone")
            else:
                origin = run(["git", "-C", str(clone), "remote", "get-url", "origin"])
                origin_ok = origin is not None and origin.returncode == 0 and bool(origin.stdout.strip())
                branch_ok = False
                if origin_ok:
                    remote_ref = run(["git", "-C", str(clone), "rev-parse", "--verify", f"refs/remotes/origin/{base}"])
                    local_ref = run(["git", "-C", str(clone), "rev-parse", "--verify", f"refs/heads/{base}"])
                    branch_ok = any(r is not None and r.returncode == 0 for r in (remote_ref, local_ref))
                if not origin_ok:
                    checker.bad(f"clone {name}", "no origin remote", f"add the origin remote for {slug}")
                elif not branch_ok:
                    checker.bad(f"clone {name}", f"base branch {base} not found", f"git -C {clone} fetch origin {base}")
                else:
                    checker.good(f"clone {name}", f"git clone with base branch {base}")
            user_name = run(["git", "-C", str(clone), "config", "--get", "user.name"])
            user_email = run(["git", "-C", str(clone), "config", "--get", "user.email"])
            name_set = user_name is not None and user_name.returncode == 0 and bool(user_name.stdout.strip())
            email_set = user_email is not None and user_email.returncode == 0 and bool(user_email.stdout.strip())
            if name_set and email_set:
                checker.good(f"git name {name}", "user.name and user.email are set")
            else:
                checker.bad(f"git name {name}", "user.name or user.email is missing",
                            f"set git -C {clone} config user.name and user.email")

    if have_gh:
        labels_source = runpy.run_path(str(HERE / "coo-labels.py"))
        expected = {label[0] for label in labels_source["LABELS"]}
        trusted = coo_config.opt(cfg, "security.trusted_label", "coo-approved")
        expected.add(trusted)
        for name in names:
            slug = f"{org}/{name}"
            listed = run(["gh", "label", "list", "-R", slug, "--limit", "200", "--json", "name"])
            if listed is None or listed.returncode != 0:
                checker.bad(f"labels {slug}", "cannot list labels", "check gh auth and repository name")
                continue
            try:
                have = {item["name"] for item in json.loads(listed.stdout or "[]") if isinstance(item, dict) and "name" in item}
            except (ValueError, TypeError):
                checker.bad(f"labels {slug}", "could not read label list", "check gh auth and repository name")
                continue
            missing = sorted(expected - have)
            if missing:
                checker.bad(f"labels {slug}", f"missing {len(missing)} label(s): {', '.join(missing[:5])}",
                            f"python3 tools/coo-labels.py --repo {name} --apply")
            else:
                checker.good(f"labels {slug}", f"{len(expected)} standard labels present")

    if have_gh:
        fallback = list(coo_config.opt(cfg, "checks.required_fallback", []) or [])
        for name in names:
            slug = f"{org}/{name}"
            protection = run(["gh", "api", f"repos/{slug}/branches/{base}/protection"])
            if protection is None or protection.returncode != 0:
                checker.bad(f"branch protection {slug}", f"cannot read protection for {base}",
                            "add branch protection requiring the coo-check status (see docs/getting-started.md)")
                continue
            try:
                data = json.loads(protection.stdout or "{}")
                status = data.get("required_status_checks") or {}
                contexts = [c for c in (status.get("contexts") or []) if isinstance(c, str) and c]
                if not contexts:
                    contexts = [c.get("context") for c in (status.get("checks") or [])
                                if isinstance(c, dict) and isinstance(c.get("context"), str) and c.get("context")]
                enforce = data.get("enforce_admins")
                admins_enforced = enforce is True or (isinstance(enforce, dict) and enforce.get("enabled") is True)
            except (ValueError, TypeError, AttributeError):
                contexts = []
                admins_enforced = False
            if not contexts:
                checker.bad(f"branch protection {slug}", f"{base} has no required status checks",
                            "add the coo-check status to required checks (see docs/getting-started.md)")
            elif not admins_enforced:
                checker.bad(f"branch protection {slug}", f"{base} does not enforce the rule for admins",
                            "enable Include administrators or set enforce_admins true in branch protection")
            elif fallback and set(fallback) != set(contexts):
                checker.bad(f"branch protection {slug}",
                            f"required checks {', '.join(contexts)} do not match [checks].required_fallback",
                            f"set required_fallback to {json.dumps(contexts)} in coo.toml")
            else:
                checker.good(f"branch protection {slug}", f"{base} requires {', '.join(contexts)} and enforces admins")

    lanes = coo_config.opt(cfg, "lanes.commands", {}) or {}
    for required in ("author", "reviewer"):
        if not isinstance(lanes, dict) or not str(lanes.get(required, "")).strip():
            checker.bad(f"lane {required}", "command is not set", f"set [lanes.commands].{required} in coo.toml")
    if isinstance(lanes, dict):
        for lane in sorted(lanes):
            command = str(lanes.get(lane) or "").strip()
            if not command:
                checker.bad(f"lane {lane}", "command is empty", f"set [lanes.commands].{lane} in coo.toml")
                continue
            syntax = run(["bash", "-n", "-c", command])
            if syntax is None or syntax.returncode != 0:
                checker.bad(f"lane {lane}", "shell syntax error", f"fix [lanes.commands].{lane} in coo.toml")
                continue
            executable = extract_executable(command)
            if not executable:
                checker.bad(f"lane {lane}", "no program found in command", f"set [lanes.commands].{lane} in coo.toml")
                continue
            if shutil.which(executable) is None:
                checker.bad(f"lane {lane}", f"program not found: {executable}",
                            f"put {executable} on PATH or fix [lanes.commands].{lane}")
                continue
            program = pathlib.Path(executable).name
            checker.good(f"lane {lane}", f"{program} found; lane program not run by doctor")

    loop_names = ("coo-autofill.py", "coo-pipeline.py")
    found = {loop: set() for loop in loop_names}
    crontab = shutil.which("crontab")
    if crontab:
        listed = run([crontab, "-l"])
        text = listed.stdout if listed is not None and listed.returncode == 0 else ""
        active = "\n".join(line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#"))
        for loop in loop_names:
            if loop in active:
                found[loop].add("cron")
    home = pathlib.Path.home()
    launch_dir = home / "Library" / "LaunchAgents"
    if launch_dir.is_dir():
        for plist in sorted(launch_dir.glob("*.plist")):
            try:
                plist_text = plist.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for loop in loop_names:
                if loop in plist_text:
                    found[loop].add("launchd")
    systemd_dir = home / ".config" / "systemd" / "user"
    if systemd_dir.is_dir():
        wants_dir = systemd_dir / "timers.target.wants"
        service_loops = {}
        for service in sorted(systemd_dir.glob("*.service")):
            try:
                service_text = service.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            loops_here = [loop for loop in loop_names if loop in service_text]
            if loops_here:
                service_loops[service.name] = loops_here
        for timer in sorted(systemd_dir.glob("*.timer")):
            try:
                timer_text = timer.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            unit_target = None
            for line in timer_text.splitlines():
                match = re.match(r"^\s*Unit\s*=\s*(\S+)\s*$", line)
                if match:
                    unit_target = match.group(1)
            target = unit_target or f"{timer.stem}.service"
            if target not in service_loops:
                continue
            enabled = wants_dir / timer.name
            try:
                if not enabled.is_symlink() or enabled.resolve(strict=True) != timer.resolve():
                    continue
            except OSError:
                continue
            for loop in service_loops[target]:
                found[loop].add("systemd")
    missing = [loop for loop in loop_names if not found[loop]]
    if missing:
        checker.bad("timers", f"missing timer for {', '.join(missing)}",
                    "add the timer lines from docs/getting-started.md, or use launchd or systemd as in docs/how-to/run-by-itself.md")
    else:
        methods = sorted({method for loop in loop_names for method in found[loop]})
        checker.good("timers", f"autofill and pipeline are scheduled ({', '.join(methods)})")

    target = repos_root if repos_root.exists() else pathlib.Path.home()
    try:
        free_gb = shutil.disk_usage(target).free / (1024 ** 3)
    except OSError:
        checker.bad("disk", "cannot read free disk space", "check the configured repos_root path")
    else:
        soft = coo_config.opt(cfg, "tidy.disk_soft_gb", 10)
        if free_gb < 1:
            checker.bad("disk", f"{free_gb:.1f} GB free, need at least 1 GB", "free disk space, then run doctor again")
        elif isinstance(soft, (int, float)) and free_gb < soft:
            checker.good("disk", f"{free_gb:.1f} GB free (below tidy soft limit {soft} GB; cleanup will help)")
        else:
            checker.good("disk", f"{free_gb:.1f} GB free")

    print(f"doctor: {checker.ok} OK, {checker.failed} need repair")
    return 0 if checker.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
