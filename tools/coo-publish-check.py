#!/usr/bin/env python3
"""Offline, read-only checks for a public-ready coo repository."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent.parent


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f": {detail}" if detail else ""))
    return bool(ok)


def read(rel):
    path = ROOT / rel
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def has_public_matrix(workflow):
    lines = [_strip_yaml_comment(line) for line in workflow.splitlines()]
    start = next((i for i, line in enumerate(lines) if line.strip() == "matrix:"), None)
    if start is None:
        return False
    indent = len(lines[start]) - len(lines[start].lstrip())
    block = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        block.append(line)
    values = _matrix_values(block)
    return {"ubuntu-latest", "macos-latest"} <= values.get("os", set()) and {
        "3.11", "3.12", "3.13", "3.x"
    } <= values.get("python", set())


def _strip_yaml_comment(line):
    """Remove a YAML comment marker outside a quoted scalar."""
    quote = None
    escaped = False
    i = 0
    while i < len(line):
        char = line[i]
        if quote == '"':
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif quote == "'":
            if char == quote:
                if i + 1 < len(line) and line[i + 1] == "'":
                    i += 1
                else:
                    quote = None
        elif char in ("'", '"'):
            quote = char
        elif char == "#" and (i == 0 or line[i - 1].isspace()):
            return line[:i]
        i += 1
    return line


def _scalar(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return value


def _matrix_values(block):
    """Read inline and block YAML sequences for matrix os/python keys."""
    values = {}
    active_key = None
    active_indent = None
    for line in block:
        stripped = line.strip()
        if not stripped:
            continue
        indent = len(line) - len(line.lstrip())
        match = re.match(r"(os|python)\s*:\s*(.*)$", stripped)
        if match:
            active_key = match.group(1)
            active_indent = indent
            raw = match.group(2).strip()
            if raw.startswith("[") and raw.endswith("]"):
                values.setdefault(active_key, set()).update(
                    _scalar(item) for item in raw[1:-1].split(",") if item.strip()
                )
            continue
        if active_key and indent > active_indent and stripped.startswith("-"):
            values.setdefault(active_key, set()).add(_scalar(stripped[1:]))
        elif indent <= (active_indent if active_indent is not None else -1):
            active_key = None
            active_indent = None
    return values


def has_triggers(workflow):
    """Return whether the root ``on`` mapping has both required keys."""
    lines = workflow.splitlines()
    root = next((i for i, line in enumerate(lines)
                 if not line.lstrip().startswith("#") and re.fullmatch(r"on:\s*(?:#.*)?", line)), None)
    if root is None:
        return False

    root_indent = len(lines[root]) - len(lines[root].lstrip())
    child_indent = None
    triggers = set()
    for line in lines[root + 1:]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= root_indent:
            break
        if child_indent is None:
            child_indent = indent
        if indent != child_indent:
            continue
        match = re.match(r"([A-Za-z_][A-Za-z0-9_-]*)\s*:", stripped)
        if match:
            triggers.add(match.group(1))
    return {"push", "pull_request"} <= triggers


def guard_test_passes(root):
    """Run the optional guard test against a public-ready workflow fixture."""
    root = Path(root)
    guard = root / "tests" / "test_ci_workflow.py"
    if not guard.exists():
        return True
    public_workflow = (
        "on:\n  push:\n  pull_request:\njobs:\n  check:\n"
        "    strategy:\n      matrix:\n"
        "        os: [ubuntu-latest, macos-latest]\n"
        '        python: ["3.11", "3.12", "3.13", "3.x"]\n'
    )
    try:
        with tempfile.TemporaryDirectory() as temp:
            fixture = Path(temp)
            (fixture / ".github" / "workflows").mkdir(parents=True)
            (fixture / "tests").mkdir()
            (fixture / "tests" / "__init__.py").write_text("", encoding="utf-8")
            (fixture / ".github" / "workflows" / "ci.yml").write_text(public_workflow, encoding="utf-8")
            shutil.copyfile(guard, fixture / "tests" / "test_ci_workflow.py")
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "tests.test_ci_workflow", "-q"],
                cwd=fixture, capture_output=True, text=True, timeout=60,
            )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def run(root=ROOT):
    global ROOT
    ROOT = Path(root)
    results = []
    workflow = read(".github/workflows/ci.yml")
    results.append(check("CI push and pull_request triggers", workflow is not None and has_triggers(workflow)))
    results.append(check("CI public OS and Python matrix", workflow is not None and has_public_matrix(workflow)))
    owners = read(".github/CODEOWNERS")
    results.append(check("CODEOWNERS placeholders removed", owners is not None and "your-org" not in owners.lower() and not any("placeholder" in line.lower() for line in owners.splitlines())))
    issue = read(".github/ISSUE_TEMPLATE/config.yml")
    results.append(check("security URL placeholder removed", issue is not None and "your-org" not in issue.lower()))
    readme = read("README.md")
    results.append(check("README status updated", readme is not None and "unpublished draft" not in readme.lower()))
    results.append(check("CI guard test permits public workflow", guard_test_passes(ROOT)))
    for rel in ("LICENSE", "SECURITY.md", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md"):
        results.append(check(f"required public file {rel}", read(rel) is not None))
    version = read("VERSION")
    changelog = read("CHANGELOG.md")
    section = bool(version and changelog and f"## [{version.strip()}]" in changelog)
    results.append(check("VERSION has a CHANGELOG section", section))
    passed = sum(results)
    print(f"publish-check: {passed}/{len(results)} checks passed; {'public-ready' if all(results) else 'not public-ready'}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(run())
