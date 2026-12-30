"""Offline tests for the publication preflight and label bootstrap tools."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).parents[1]
PUBLISH = ROOT / "tools" / "coo-publish-check.py"
LABELS = ROOT / "tools" / "coo-labels.py"


def load_publish():
    spec = importlib.util.spec_from_file_location("publish_check", PUBLISH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PublishCheckTests(unittest.TestCase):
    def test_private_repo_fixture_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                ".github/workflows/ci.yml": "on:\n  workflow_dispatch:\njobs:\n  check:\n    matrix:\n      os: [ubuntu-latest]\n      python: [\"3.11\", \"3.13\"]\n",
                ".github/CODEOWNERS": "# Placeholder team\n* @your-org/maintainers\n",
                ".github/ISSUE_TEMPLATE/config.yml": "url: https://github.com/your-org/coo/security/advisories/new\n",
                "README.md": "Status: v0.1.0, unpublished draft.\n",
                "tests/__init__.py": "",
                "LICENSE": "MIT\n", "SECURITY.md": "Security policy\n",
                "CONTRIBUTING.md": "Contributing\n", "CODE_OF_CONDUCT.md": "Conduct\n",
                "VERSION": "1.2.3\n", "CHANGELOG.md": "## [1.2.3]\n",
            }
            for rel, content in files.items():
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            result = load_publish().run(root)
            self.assertEqual(result, 1)

    def test_public_ready_fixture_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                ".github/workflows/ci.yml": "on:\n  push:\n  pull_request:\njobs:\n  check:\n    matrix:\n      os: [ubuntu-latest, macos-latest]\n      python: [\"3.11\", \"3.12\", \"3.13\", \"3.x\"]\n",
                ".github/CODEOWNERS": "* @public/maintainers\n",
                ".github/ISSUE_TEMPLATE/config.yml": "url: https://github.com/public/coo/security/advisories/new\n",
                "README.md": "Status: ready for review.\n",
                "tests/__init__.py": "",
                "tests/test_ci_workflow.py": (
                    "import unittest\n"
                    "class UpdatedWorkflowTests(unittest.TestCase):\n"
                    "    def test_public_workflow(self):\n"
                    "        self.assertTrue(True)\n"
                ),
                "LICENSE": "MIT\n", "SECURITY.md": "Security policy\n",
                "CONTRIBUTING.md": "Contributing\n", "CODE_OF_CONDUCT.md": "Conduct\n",
                "VERSION": "1.2.3\n", "CHANGELOG.md": "## [1.2.3]\n",
            }
            for rel, content in files.items():
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            self.assertEqual(load_publish().run(root), 0)

    def test_commented_trigger_lines_do_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = root / ".github/workflows/ci.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text(
                "on:\n  workflow_dispatch:\n#  push:\n#  pull_request:\n"
                "jobs:\n  check:\n    strategy:\n      matrix:\n"
                "        os: [ubuntu-latest, macos-latest]\n"
                "        python: [\"3.11\", \"3.12\", \"3.13\", \"3.x\"]\n",
                encoding="utf-8",
            )
            self.assertFalse(load_publish().has_triggers(workflow.read_text(encoding="utf-8")))

    def test_commented_matrix_values_do_not_pass(self):
        workflow = (
            "jobs:\n  check:\n    strategy:\n      matrix:\n"
            "        # os: [ubuntu-latest, macos-latest]\n"
            "        os: [ubuntu-latest] # macos-latest\n"
            '        python: ["3.11"] # "3.12", "3.13", "3.x"\n'
        )
        self.assertFalse(load_publish().has_public_matrix(workflow))

    def test_different_private_only_guard_assertion_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests = root / "tests"
            tests.mkdir()
            (tests / "__init__.py").write_text("", encoding="utf-8")
            (tests / "test_ci_workflow.py").write_text(
                "import unittest\n"
                "workflow_trigger = 'push and pull_request'\n"
                "class PrivateWorkflowTests(unittest.TestCase):\n"
                "    def test_private_only(self):\n"
                "        self.assertEqual(workflow_trigger, 'workflow_dispatch only')\n",
                encoding="utf-8",
            )
            self.assertFalse(load_publish().guard_test_passes(root))

    def test_missing_guard_test_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(load_publish().guard_test_passes(tmp))

    def test_private_guard_passes_private_workflow_but_is_rejected_for_public(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = root / ".github/workflows/ci.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text(
                'on:\n  workflow_dispatch:\njobs:\n  check:\n'
                '    matrix:\n      os: [ubuntu-latest]\n'
                '      python: ["3.11", "3.13"]\n',
                encoding="utf-8",
            )
            tests = root / "tests"
            tests.mkdir()
            (tests / "__init__.py").write_text("", encoding="utf-8")
            (tests / "test_ci_workflow.py").write_text(
                "from pathlib import Path\n"
                "import unittest\n"
                "WORKFLOW = Path(__file__).parents[1] / '.github/workflows/ci.yml'\n"
                "class PrivateWorkflowTests(unittest.TestCase):\n"
                "    def test_private_workflow(self):\n"
                "        text = WORKFLOW.read_text()\n"
                "        self.assertIn('workflow_dispatch:', text)\n"
                "        self.assertIn('python: [\\\"3.11\\\", \\\"3.13\\\"]', text)\n",
                encoding="utf-8",
            )
            private_result = subprocess.run(
                [sys.executable, "-m", "unittest", "tests.test_ci_workflow", "-q"],
                cwd=root, capture_output=True, text=True,
            )
            self.assertEqual(private_result.returncode, 0, private_result.stderr)
            self.assertFalse(load_publish().guard_test_passes(root))

    def test_missing_files_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_publish().run(Path(tmp)), 1)


class LabelToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Path(self.tmp.name) / "coo.toml"
        self.config.write_text(
            '[site]\norg = "public-org"\nkill_switch = "' + str(Path(self.tmp.name) / "disabled") +
            '"\n[repos]\nnames = ["sample"]\n', encoding="utf-8")

    def env(self, path=None):
        return {**os.environ, "COO_CONFIG": str(self.config), "PATH": path or os.environ.get("PATH", "")}

    def test_standard_label_list_and_commands(self):
        sys.path.insert(0, str(ROOT / "tools"))
        spec = importlib.util.spec_from_file_location("label_tool", LABELS)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.path.pop(0)
        self.assertEqual(len(module.LABELS), 12)
        self.assertEqual(module.command("public-org/sample", module.LABELS[0]),
                         ["gh", "label", "create", "backlog", "--repo", "public-org/sample", "--color", "ededed",
                          "--description", "Work not yet ready for triage", "--force"])

    def test_dry_run_prints_without_gh_call(self):
        empty_path = Path(self.tmp.name) / "dry-run-path"
        empty_path.mkdir()
        result = subprocess.run([sys.executable, str(LABELS), "--repo", "sample"], env=self.env(str(empty_path)), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 13)
        self.assertIn("gh label create backlog", result.stdout)
        self.assertIn("gh label create coo-approved", result.stdout)

    def test_custom_trusted_label_is_in_dry_run_and_apply(self):
        self.config.write_text(self.config.read_text(encoding="utf-8") + '\n[security]\ntrusted_label = "release-ok"\n', encoding="utf-8")
        fake_bin = Path(self.tmp.name) / "bin"
        fake_bin.mkdir()
        calls = Path(self.tmp.name) / "calls"
        gh = fake_bin / "gh"
        gh.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{calls}"\n', encoding="utf-8")
        gh.chmod(0o755)
        dry = subprocess.run([sys.executable, str(LABELS), "--repo", "sample"], env=self.env(str(fake_bin)), capture_output=True, text=True)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(dry.stdout.count("release-ok"), 1)
        applied = subprocess.run([sys.executable, str(LABELS), "--repo", "sample", "--apply"], env=self.env(str(fake_bin)), capture_output=True, text=True)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(calls.read_text(encoding="utf-8").count("release-ok"), 1)
        self.assertIn("applied 13 labels", applied.stdout)

    def test_standard_trusted_label_is_not_duplicated(self):
        self.config.write_text(self.config.read_text(encoding="utf-8") + '\n[security]\ntrusted_label = "security"\n', encoding="utf-8")
        result = subprocess.run([sys.executable, str(LABELS), "--repo", "sample"], env=self.env(), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 12)
        self.assertEqual(result.stdout.count("gh label create security "), 1)

    def test_apply_missing_gh_fails_clearly(self):
        empty_path = Path(self.tmp.name) / "empty-path"
        empty_path.mkdir()
        result = subprocess.run([sys.executable, str(LABELS), "--repo", "sample", "--apply"], env=self.env(str(empty_path)), capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("gh is not installed or not on PATH", result.stderr)


if __name__ == "__main__":
    unittest.main()
