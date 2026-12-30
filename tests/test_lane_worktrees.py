"""Regression tests for local product git excludes used by worktree tools."""
import pathlib
import subprocess
import tempfile
import unittest

from tests.helpers import load


class LaneWorktreeExcludeTests(unittest.TestCase):
    def test_reference_spawn_writes_exclude_once_and_never_gitignore(self):
        from tests.test_lane_reference import LaneReferenceTests

        case = LaneReferenceTests("test_spawn_creates_branch_worktree_output_and_list_registration")
        case.setUp()
        try:
            exclude = case.repo / ".git" / "info" / "exclude"
            exclude.write_text("", encoding="utf-8")
            gitignore = case.repo / ".gitignore"
            self.assertFalse(gitignore.exists())
            result = case.run_tool("spawn", "author", "sample", "issue-exclude", case.prompt)
            self.assertEqual(result.returncode, 0, result.stderr)
            case.wait_for_workers()
            lines = exclude.read_text(encoding="utf-8").splitlines()
            self.assertEqual(sum(line.strip() in (".worktrees", ".worktrees/") for line in lines), 1)
            self.assertFalse(gitignore.exists())
            self.assertNotIn(".worktrees/", subprocess.check_output(
                ["git", "-C", str(case.repo), "status", "--porcelain"], text=True))
            result = case.run_tool("spawn", "author", "sample", "issue-exclude", case.prompt)
            self.assertEqual(result.returncode, 0, result.stderr)
            case.wait_for_workers()
            lines = exclude.read_text(encoding="utf-8").splitlines()
            self.assertEqual(sum(line.strip() in (".worktrees", ".worktrees/") for line in lines), 1)
        finally:
            case.tearDown()

    def test_check_post_and_review_helpers_write_exclude_without_gitignore(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = pathlib.Path(temp) / "product"
            subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
            (repo / ".git" / "info" / "exclude").write_text("", encoding="utf-8")
            check_post = load("coo-check-post")
            review = load("coo-review")
            check_post.ensure_worktree_exclude(repo)
            review.ensure_worktree_exclude(repo)
            exclude = (repo / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()
            self.assertEqual(sum(line.strip() in (".worktrees", ".worktrees/") for line in exclude), 1)
            self.assertFalse((repo / ".gitignore").exists())


if __name__ == "__main__":
    unittest.main()
