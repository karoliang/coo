"""Regression coverage for product clone dirtiness from coo worktrees."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

class ShipWorktreeTests(unittest.TestCase):
    def run_ship_case(self, dirty=False, worktree_dir=None, different=True):
        from tests.test_ship import ShipTests

        case = ShipTests("test_clean_base_fast_forwards_after_merge")
        case.setUp()
        try:
            clone, worktree, merged, origin_tip = case.worktree_fixture(different=different, remote_ahead=True)
            exclude = clone / ".git" / "info" / "exclude"
            exclude.write_text("", encoding="utf-8")
            if worktree_dir is not None:
                # Keep the fixture clean apart from the invalid configuration so
                # the fail-closed path, rather than .worktrees dirtiness, is tested.
                exclude.write_text(".worktrees/\n", encoding="utf-8")
                if worktree_dir == "symlink-escape":
                    outside = Path(case.tmp) / "outside-worktrees"
                    outside.mkdir()
                    (clone / "symlink-escape").symlink_to(outside, target_is_directory=True)
                    exclude.write_text(".worktrees/\nsymlink-escape\n", encoding="utf-8")
                    worktree_dir = "symlink-escape"
                config = Path(case.cf)
                config.write_text(
                    config.read_text(encoding="utf-8").replace(
                        'worktree_dir = ".worktrees"',
                        f"worktree_dir = {json.dumps(worktree_dir)}",
                    ),
                    encoding="utf-8",
                )
            if dirty:
                (clone / "uncommitted").write_text("dirty\n", encoding="utf-8")
            result = case.ship(cwd=clone, head=case.state["head"])
            actual = subprocess.check_output(["git", "-C", str(clone), "rev-parse", "HEAD"], text=True).strip()
            return result, actual, merged, origin_tip, worktree
        finally:
            case.tearDown()

    def test_active_worktree_without_exclude_does_not_block_fast_forward(self):
        result, actual, _, origin_tip, worktree = self.run_ship_case()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(actual, origin_tip)
        self.assertTrue(worktree.exists())

    def test_real_untracked_file_still_skips_fast_forward_once(self):
        result, actual, merged, _, _ = self.run_ship_case(dirty=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.count("dirty; skipped fast-forward"), 1, result.stdout)
        self.assertIn("product clone", result.stdout)
        self.assertEqual(actual, merged)

    def assert_invalid_worktree_dir_skips_fast_forward(self, worktree_dir):
        result, actual, merged, _, _ = self.run_ship_case(worktree_dir=worktree_dir, different=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.count("dirty; skipped fast-forward"), 1, result.stdout)
        self.assertIn("product clone", result.stdout)
        self.assertEqual(actual, merged)

    def test_absolute_worktree_dir_fails_closed(self):
        with tempfile.TemporaryDirectory() as outside:
            self.assert_invalid_worktree_dir_skips_fast_forward(outside)

    def test_traversal_worktree_dir_fails_closed(self):
        self.assert_invalid_worktree_dir_skips_fast_forward("../outside")

    def test_symlink_escaping_worktree_dir_fails_closed(self):
        self.assert_invalid_worktree_dir_skips_fast_forward("symlink-escape")


if __name__ == "__main__":
    unittest.main()
