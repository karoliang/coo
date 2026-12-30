import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "coo-check-post.py"


def call(*args, cwd=None, env=None):
    return subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True)


class CheckPostTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repos = self.root / "repos"
        self.repos.mkdir()
        self.remote = self.root / "remote.git"
        call("git", "init", "--bare", str(self.remote)).check_returncode()
        self.clone = self.repos / "product"
        call("git", "clone", str(self.remote), str(self.clone)).check_returncode()
        call("git", "-C", str(self.clone), "config", "user.name", "Test").check_returncode()
        call("git", "-C", str(self.clone), "config", "user.email", "test@example.invalid").check_returncode()
        (self.clone / "tools").mkdir()
        self.gate = self.clone / "tools" / "coo-check.sh"
        self.gate.write_text("#!/bin/bash\nexit \"${GATE_EXIT:-0}\"\n")
        self.gate.chmod(0o755)
        call("git", "-C", str(self.clone), "add", "tools/coo-check.sh").check_returncode()
        call("git", "-C", str(self.clone), "commit", "-m", "gate fixture").check_returncode()
        call("git", "-C", str(self.clone), "branch", "-M", "main").check_returncode()
        call("git", "-C", str(self.clone), "push", "-u", "origin", "main").check_returncode()
        self.head = call("git", "-C", str(self.clone), "rev-parse", "HEAD").stdout.strip()
        self.config = self.root / "coo.toml"
        self.config.write_text(f'[site]\norg="example-org"\nrepos_root="{self.repos}"\n')
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.ghlog = self.root / "gh.log"
        gh = self.bin / "gh"
        gh.write_text(
            "#!/bin/sh\n"
            f'printf "%s\\n" "$*" >> "{self.ghlog}"\n'
            'if [ "$1" = pr ]; then printf \'{"headRefOid":"' + self.head + '"}\\n\'; fi\n'
        )
        gh.chmod(0o755)
        self.env = os.environ.copy()
        self.env.update({"COO_CONFIG": str(self.config), "COO_SECRET": "must-not-leak", "PATH": str(self.bin) + os.pathsep + os.environ["PATH"]})

    def tearDown(self):
        self.tmp.cleanup()

    def run_post(self, pr_or_sha, env=None):
        return call(sys.executable, str(SCRIPT), "product", pr_or_sha, env={**self.env, **(env or {})})

    def test_gate_pass_posts_success_at_exact_sha_and_removes_worktree(self):
        result = self.run_post(self.head)
        self.assertEqual(result.returncode, 0, result.stderr)
        posted = self.ghlog.read_text()
        self.assertIn(f"repos/example-org/product/statuses/{self.head}", posted)
        self.assertIn("state=success", posted)
        self.assertIn("context=coo-check", posted)
        self.assertFalse(list((self.clone / ".worktrees").glob("check-*")))

    def test_configured_command_runs_in_detached_worktree(self):
        check = self.clone / "project-check.sh"
        marker = self.root / "configured-check-cwd"
        check.write_text(
            "#!/bin/sh\n"
            f"pwd > '{marker}'\n"
            "if test -f .git && test -f tools/coo-check.sh; then exit 9; fi\n"
            "exit 0\n"
        )
        call("git", "-C", str(self.clone), "add", "project-check.sh").check_returncode()
        call("git", "-C", str(self.clone), "commit", "-m", "configured check").check_returncode()
        call("git", "-C", str(self.clone), "push", "origin", "main").check_returncode()
        self.head = call("git", "-C", str(self.clone), "rev-parse", "HEAD").stdout.strip()
        self.config.write_text(f'[site]\norg="example-org"\nrepos_root="{self.repos}"\n[repos]\ncheck_command="sh project-check.sh"\n')
        result = self.run_post(self.head)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertTrue(marker.exists(), result.stderr)
        posted = self.ghlog.read_text()
        self.assertIn("state=failure", posted)
        self.assertNotIn("state=success", posted)
        check_cwd = Path(marker.read_text().strip())
        self.assertEqual(check_cwd.parent.resolve(), self.clone.resolve() / ".worktrees")
        self.assertTrue(check_cwd.name.startswith("check-"))
        self.assertFalse(check_cwd.exists())

    def test_missing_default_command_posts_no_status_and_removes_worktree(self):
        self.gate.unlink()
        call("git", "-C", str(self.clone), "add", "-u").check_returncode()
        call("git", "-C", str(self.clone), "commit", "-m", "missing default check").check_returncode()
        call("git", "-C", str(self.clone), "push", "origin", "main").check_returncode()
        self.head = call("git", "-C", str(self.clone), "rev-parse", "HEAD").stdout.strip()
        self.ghlog.unlink(missing_ok=True)
        result = self.run_post(self.head)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stderr.count("coo-check-post:"), 1)
        self.assertIn("tools/coo-check.sh", result.stderr)
        self.assertIn("repos.check_command", result.stderr)
        self.assertFalse(self.ghlog.exists())
        self.assertFalse(list((self.clone / ".worktrees").glob("check-*")))

    def test_gate_failure_posts_failure_and_returns_nonzero(self):
        result = self.run_post(self.head, {"GATE_EXIT": "9"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("state=failure", self.ghlog.read_text())
        self.assertNotIn("state=success", self.ghlog.read_text())
        self.assertFalse(list((self.clone / ".worktrees").glob("check-*")))

    def test_pr_number_resolves_head_with_gh(self):
        result = self.run_post("12")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("pr view 12 -R example-org/product --json headRefOid", self.ghlog.read_text())
        self.assertIn(f"statuses/{self.head}", self.ghlog.read_text())

    def test_caller_coo_environment_is_cleared_for_gate(self):
        self.gate.write_text("#!/bin/bash\n[ -z \\\"${COO_SECRET:-}\\\" ] && [ -z \\\"${COO_CONFIG:-}\\\" ]\n")
        result = self.run_post(self.head)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("state=success", self.ghlog.read_text())

    def test_missing_gh_fails_without_posting_success(self):
        self.ghlog.unlink(missing_ok=True)
        bin_dir = self.root / "only-git-bin"
        bin_dir.mkdir()
        for command in ("git", "bash"):
            source = call("which", command).stdout.strip()
            (bin_dir / command).symlink_to(source)
        result = self.run_post(self.head, {"PATH": str(bin_dir)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("gh is not installed", result.stderr)
        self.assertFalse(self.ghlog.exists())

    def test_invalid_argument_fails(self):
        result = call(sys.executable, str(SCRIPT), "product", "not-a-pr-or-sha", env=self.env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("positive PR number", result.stderr)


if __name__ == "__main__":
    unittest.main()
