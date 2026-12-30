"""Compare the troubleshooting page with the stop messages in the tools, and check the docs index."""
import ast
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
DOCS = ROOT / "docs"
TROUBLE = DOCS / "troubleshooting.md"
WORDS = DOCS / "words.md"
FAQ = DOCS / "faq.md"
INDEX = DOCS / "README.md"

WRAPPERS = {
    "coo-check-post: <>",
    "coo-init: <>",
    "coo-init: <>: <>",
    "coo-review: <>",
    "coo-mail: <>",
    "refused: <>",
    "coo-apply-guard: refused: <>",
}
NOT_STOP = {
    "usage: coo_config.py get section.key",
    "coo-init: edit [lanes.commands] in coo.toml for your agent program",
}
SHELL_NOT_STOP = (
    "ok ", "run ", "skip ", "dry-run:", "require a review verdict", "merge via ",
    "PR #<> is behind main; merging", "PR #<> files changed on main; running",
    "WARNING:", "merged ", "$(date", "note:", "warning:", "would delete",
    "dry run:", "coo-check: all good",
)


def norm(text):
    text = re.sub(r"<[^>]*>", "<>", text)
    text = re.sub(r"\{[^{}]*\}", "<>", text)
    return re.sub(r"\s+", " ", text).strip()


def template(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "<>" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = template(node.left), template(node.right)
        if left is not None and right is not None:
            return left + right
        if left is not None:
            return left + "<>"
        if right is not None:
            return "<>" + right
    return None


def python_messages():
    """(file, template) for every string a Python tool passes to a stop-style call."""
    found = []
    for path in sorted(TOOLS.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else (func.attr if isinstance(func, ast.Attribute) else "")
                if name in ("fail", "die") and node.args:
                    text = template(node.args[0])
                elif (name == "exit" and isinstance(func, ast.Attribute)
                      and getattr(func.value, "id", None) == "sys" and node.args):
                    text = template(node.args[0])
                elif name == "print" and node.args and (
                        any(k.arg == "file" and "stderr" in ast.unparse(k.value) for k in node.keywords)
                        or (template(node.args[0]) or "").startswith("coo-check-post: coo-check failed")):
                    text = template(node.args[0])
                elif name == "log" and node.args:
                    text = template(node.args[0])
                    if text and "aborting" not in text and "fail closed" not in text:
                        text = None
                else:
                    text = None
                if text:
                    found.append((path.name, text))
            elif isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                func = node.exc.func
                name = func.id if isinstance(func, ast.Name) else ""
                if name in ("ValueError", "RuntimeError", "InitError") and node.exc.args:
                    text = template(node.exc.args[0])
                    if text:
                        found.append((path.name, text))
            elif isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple) and len(node.value.elts) == 2:
                first, second = node.value.elts
                if isinstance(first, ast.Constant) and (isinstance(first.value, int) or first.value is None):
                    text = template(second)
                    if text:
                        found.append((path.name, text))
            elif isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                if path.name == "coo_lib.py" and node.value.value.startswith("state_dir "):
                    found.append((path.name, node.value.value))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if path.name == "coo_lib.py" and node.value.startswith("coo: "):
                    found.append((path.name, node.value))
                if path.name == "coo-ci.py" and (node.value.startswith("coo-ci: ") or node.value.startswith("ci: not green: ")):
                    found.append((path.name, node.value))
                if path.name == "coo-allowed-files.py" and node.value.startswith("coo-allowed-files: "):
                    found.append((path.name, node.value))
    return found


def shell_messages():
    """(file, normalized template) for every echo/printf message in the shell tools."""
    found = []
    for path in sorted(TOOLS.glob("*.sh")):
        for raw in path.read_text(encoding="utf-8").splitlines():
            for match in re.finditer(r'echo "([^"]*)"|printf \'([^\']*)\'', raw):
                text = (match.group(1) or match.group(2)).replace("\\n", "")
                text = re.sub(r"\$\{[^}]*\}|\$[A-Za-z_][A-Za-z0-9_]*|\$[0-9@*#?]|%[sd]", "<>", text)
                text = norm(text)
                if not text or text in ("<>", "<> <>", "<>/<>"):
                    continue
                if any(text.startswith(prefix) for prefix in SHELL_NOT_STOP):
                    continue
                found.append((path.name, text))
    return found


def doctor_check_names():
    """Every check name the doctor can print, as normalized templates."""
    tree = ast.parse((TOOLS / "coo-doctor.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else (func.attr if isinstance(func, ast.Attribute) else "")
        if name == "bad" and node.args:
            text = template(node.args[0])
            if text and norm(text) != "<>":
                names.add(norm(text))
        elif name == "version_check" and len(node.args) > 1:
            text = template(node.args[1])
            if text:
                names.add(norm(text))
    return names


class TroubleshootingTests(unittest.TestCase):
    def setUp(self):
        self.doc = norm(TROUBLE.read_text(encoding="utf-8"))

    def test_python_stop_messages_are_listed(self):
        missing = []
        for filename, raw in python_messages():
            text = norm(raw)
            if not text or text in WRAPPERS or text in NOT_STOP:
                continue
            if text.startswith("ok ") or text == "ok":
                continue
            if text not in self.doc:
                missing.append(f"{filename}: {text}")
        self.assertEqual(missing, [], "stop messages missing from docs/troubleshooting.md")

    def test_shell_stop_messages_are_listed(self):
        missing = [f"{name}: {text}" for name, text in shell_messages() if text not in self.doc]
        self.assertEqual(missing, [], "shell stop messages missing from docs/troubleshooting.md")

    def test_doctor_check_names_are_listed(self):
        names = doctor_check_names()
        self.assertIn("python", names)
        self.assertIn("timers", names)
        self.assertIn("branch protection <>", names)
        missing = sorted(name for name in names if name not in self.doc)
        self.assertEqual(missing, [], "doctor check names missing from docs/troubleshooting.md")

    def test_troubleshooting_page_links_work(self):
        text = TROUBLE.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#]+)", text):
            if "://" in target:
                continue
            self.assertTrue((TROUBLE.parent / target).resolve().exists(), target)
        self.assertLessEqual(len(text.splitlines()), 200)

    def test_docs_index_has_three_paths_and_links_every_page(self):
        text = INDEX.read_text(encoding="utf-8")
        for heading in ("## Look:", "## Set up:", "## Run already:"):
            self.assertIn(heading, text)
        targets = set()
        for target in re.findall(r"\]\(([^)#]+)", text):
            if "://" in target:
                continue
            path = (INDEX.parent / target).resolve()
            self.assertTrue(path.exists(), target)
            targets.add(path)
        for page in sorted(DOCS.rglob("*.md")):
            if page == INDEX:
                continue
            self.assertIn(page.resolve(), targets, f"{page.relative_to(ROOT)} is not linked from docs/README.md")

    def test_words_is_one_table_and_covers_core_terms(self):
        text = WORDS.read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if line.startswith("|")]
        self.assertGreater(len(rows), 30)
        for row in rows:
            self.assertEqual(row.count("|"), 3, row)
        for term in ("seat", "worker", "lane", "ticket", "spec", "allowed_files", "tier", "verdict", "ledger",
                     "worktree", "kill switch", "state_dir", "cap", "timer", "seat merge", "CTO stamp",
                     "agent program, agent command", "status check", "branch protection"):
            self.assertIn(f"| {term} |", text)

    def test_kill_switch_docs_do_not_overclaim_or_omit_tools(self):
        for path in (FAQ, DOCS / "setup.md", DOCS / "words.md", DOCS / "how-coo-works.md", DOCS / "how-to" / "stop-and-pause.md"):
            lowered = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("every tool that writes or deletes", lowered, path.name)
            self.assertNotIn("every coo tool that writes or deletes", lowered, path.name)
            self.assertNotIn("stops every tool", lowered, path.name)
            self.assertNotIn("change repositories or state", lowered, path.name)
            self.assertNotIn("before changing anything", lowered, path.name)
            self.assertNotIn("before they change anything", lowered, path.name)
        faq = FAQ.read_text(encoding="utf-8")
        for tool in ("coo-init", "coo-check-post", "coo-apply-guard", "coo-lane-reference.sh"):
            self.assertIn(tool, faq)

    def test_faq_covers_safety_cost_rights_and_never_does(self):
        text = FAQ.read_text(encoding="utf-8")
        for phrase in ("## Is coo safe to run?", "## What does it cost?", "## What rights do I keep?", "## What does coo never do?"):
            self.assertIn(phrase, text)
        self.assertNotIn("—", text)


if __name__ == "__main__":
    unittest.main()
