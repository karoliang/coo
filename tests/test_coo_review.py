import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "coo-review.py"


def call(*args, cwd=None, env=None):
    return subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True)


class ReviewTests(unittest.TestCase):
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
        (self.clone / "README.md").write_text("base\n")
        call("git", "-C", str(self.clone), "add", "README.md").check_returncode()
        call("git", "-C", str(self.clone), "commit", "-m", "base").check_returncode()
        call("git", "-C", str(self.clone), "branch", "-M", "main").check_returncode()
        call("git", "-C", str(self.clone), "push", "-u", "origin", "main").check_returncode()
        call("git", "-C", str(self.clone), "checkout", "-b", "example-org/issue25").check_returncode()
        (self.clone / "README.md").write_text("review head\n")
        call("git", "-C", str(self.clone), "commit", "-am", "pr head").check_returncode()
        self.head = call("git", "-C", str(self.clone), "rev-parse", "HEAD").stdout.strip()
        call("git", "-C", str(self.clone), "push", "origin", "HEAD:refs/pull/12/head").check_returncode()
        self.config = self.root / "coo.toml"
        self.state = self.root / "state"
        self.ledger = self.root / "verdicts.jsonl"
        self.config.write_text(
            f'[site]\norg="example-org"\nrepos_root="{self.repos}"\n'
            f'state_dir="{self.state}"\nverdicts_file="{self.ledger}"\nkill_switch="{self.root / "disabled"}"\n'
            '[lanes]\nreviewer_lane="reviewer"\nsecurity_lanes=["security"]\n[lanes.commands]\n'
            'reviewer="COO_PROMPT=\\\"$COO_PROMPT\\\" COO_OUT=\\\"$COO_OUT\\\" '
            'COO_LANE=\\\"$COO_LANE\\\" COO_REPO=\\\"$COO_REPO\\\" '
            'COO_TAG=\\\"$COO_TAG\\\" COO_WORKTREE=\\\"$COO_WORKTREE\\\" fake-reviewer"\n'
            'security="COO_PROMPT=\\\"$COO_PROMPT\\\" COO_OUT=\\\"$COO_OUT\\\" '
            'COO_LANE=\\\"$COO_LANE\\\" COO_REPO=\\\"$COO_REPO\\\" '
            'COO_TAG=\\\"$COO_TAG\\\" COO_WORKTREE=\\\"$COO_WORKTREE\\\" fake-reviewer"\n'
        )
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.ghlog = self.root / "gh.log"
        self.gh = self.bin / "gh"
        self.check_marker = self.root / "check-cwd"
        self.default_check = f'test -f README.md && echo "$PWD" > {self.check_marker}'
        self.pr = {"headRefOid": self.head, "headRefName": "example-org/issue25",
                   "title": "Implement review token=pr-title-secret",
                   "body": "Closes #25\nDetails contain token=pr-body-secret", "files": ["README.md"],
                   "baseRefName": "main"}
        self.ticket = {"labels": [], "author_association": "OWNER"}
        self.set_ticket()
        self.worker = self.bin / "fake-reviewer"
        self.worker.write_text(
            "#!/bin/sh\n"
            f'printf "cwd=%s\\nCOO_SECRET=%s\\nCOO_CONFIG=%s\\nCOO_PROMPT=%s\\nCOO_OUT=%s\\nCOO_LANE=%s\\nCOO_REPO=%s\\nCOO_TAG=%s\\nCOO_WORKTREE=%s\\n" "$PWD" "${{COO_SECRET:-}}" "${{COO_CONFIG:-}}" "$COO_PROMPT" "$COO_OUT" "$COO_LANE" "$COO_REPO" "$COO_TAG" "$COO_WORKTREE" > "{self.root}/worker.env"\n'
            f'printf "review output token=output-secret\\nverdict: %s %s\\n" "${{REVIEW_VERDICT:-PASS}}" "${{REVIEW_HEAD:-{self.head}}}" > "$COO_OUT"\n'
        )
        self.worker.chmod(0o755)
        self.env = os.environ.copy()
        self.env.update({"COO_CONFIG": str(self.config), "COO_SECRET": "must-not-leak",
                         "PATH": str(self.bin) + os.pathsep + os.environ["PATH"]})

    def tearDown(self):
        self.tmp.cleanup()

    def set_ticket(self, check=None, drop_check=False, body=None):
        if body is None:
            lines = ["```", "task_class: CAN", "tier: B", "allowed_files: README.md"]
            if not drop_check:
                lines.append(f"check: {check if check is not None else self.default_check}")
            lines.append("expect: review exact head password=ticket-secret")
            lines.append("```")
            body = "\n".join(lines)
        self.ticket["body"] = body
        self.gh.write_text(
            f"#!{sys.executable}\nimport json, sys\n"
            f"open({str(self.ghlog)!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
            f"print(json.dumps({self.pr!r} if sys.argv[1] == 'pr' else {self.ticket!r}))\n"
        )
        self.gh.chmod(0o755)

    def author(self, session="author-session"):
        with self.ledger.open("a") as f:
            f.write(json.dumps({"kind": "author", "repo": "product", "ref": "example-org/issue25",
                                "session": session}) + "\n")

    def run_review(self, env=None, *args):
        return call(sys.executable, str(SCRIPT), "product", "12", *args, env={**self.env, **(env or {})})

    def rows(self):
        return [json.loads(line) for line in self.ledger.read_text().splitlines()] if self.ledger.exists() else []

    def test_creates_and_removes_exact_head_and_records_pass(self):
        self.author()
        result = self.run_review()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.clone / ".worktrees/pr12-review").exists())
        rows = self.rows()
        verdict = next(row for row in rows if row["kind"] == "review")
        self.assertEqual(verdict["head"], self.head)
        self.assertEqual(verdict["author"], "author-session")
        self.assertNotEqual(verdict["reviewer"], verdict["author"])
        prompt = (self.state / "product/work/pr12-review-prompt.md").read_text()
        self.assertIn(self.head, prompt)
        self.assertIn("task_class: CAN", prompt)
        self.assertIn("allowed_files:", prompt)
        self.assertIn("docs/REVIEW.md", prompt)
        self.assertIn("VERDICT: PASS|PASS+NOTES|FAIL|INCONCLUSIVE " + self.head, prompt)
        self.assertIn("token=[REDACTED]", prompt)
        self.assertIn("password=[REDACTED]", prompt)
        self.assertNotIn("pr-title-secret", prompt)
        self.assertNotIn("pr-body-secret", prompt)
        self.assertNotIn("ticket-secret", prompt)
        output = (self.state / "product/work/pr12-reviewer.out").read_text()
        self.assertIn("token=[REDACTED]", output)
        self.assertNotIn("output-secret", output)
        self.assertIn(f"verdict: PASS {self.head}", output)
        self.assertEqual(verdict["verdict"], "PASS")
        worker_env = (self.root / "worker.env").read_text()
        self.assertIn(f"cwd={self.clone.resolve()}/.worktrees/pr12-review", worker_env)
        self.assertIn("COO_SECRET=\nCOO_CONFIG=", worker_env)

    def test_foreign_coo_worker_values_are_cleared(self):
        self.author()
        result = self.run_review({
            "COO_PROMPT": "/foreign/prompt", "COO_LANE": "foreign-lane",
            "COO_WORKTREE": "/foreign/worktree", "COO_REPO": "foreign-repo",
            "COO_TAG": "foreign-tag", "COO_OUT": "/foreign/output",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        worker_env = dict(line.split("=", 1) for line in (self.root / "worker.env").read_text().splitlines())
        expected_worktree = self.clone / ".worktrees/pr12-review"
        expected_prompt = self.state / "product/work/pr12-review-prompt.md"
        expected_out = self.state / "product/work/pr12-reviewer.out"
        self.assertEqual(worker_env["COO_PROMPT"], str(expected_prompt))
        self.assertEqual(worker_env["COO_OUT"], str(expected_out))
        self.assertEqual(worker_env["COO_LANE"], "reviewer")
        self.assertEqual(worker_env["COO_REPO"], "product")
        self.assertEqual(worker_env["COO_TAG"], "pr12")
        self.assertEqual(worker_env["COO_WORKTREE"], str(expected_worktree))
        self.assertEqual(worker_env["COO_SECRET"], "")
        self.assertEqual(worker_env["COO_CONFIG"], "")

    def test_missing_author_refuses_without_running_reviewer(self):
        self.ledger.touch()
        result = self.run_review()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no author session recorded", result.stderr)
        self.assertFalse((self.root / "worker.env").exists())

    def test_kill_switch_refuses_without_changes(self):
        self.author()
        before = self.ledger.read_text()
        (self.root / "disabled").touch()
        result = self.run_review()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("STANDING DOWN, kill switch present", result.stderr)
        self.assertEqual(self.ledger.read_text(), before)
        self.assertFalse(self.ghlog.exists())
        self.assertFalse((self.clone / ".worktrees/pr12-review").exists())
        self.assertFalse(self.state.exists())
        self.assertFalse((self.root / "worker.env").exists())

    def test_missing_gh_refuses_without_recording_review(self):
        self.author()
        no_gh = self.root / "no-gh"
        no_gh.mkdir()
        git = no_gh / "git"
        git.symlink_to("/usr/bin/git")
        result = self.run_review({"PATH": str(no_gh)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("could not read PR information from gh", result.stderr)
        self.assertFalse(any(row["kind"] == "review" for row in self.rows()))
        self.assertFalse((self.clone / ".worktrees/pr12-review").exists())
        self.assertFalse(self.state.exists())

    def test_missing_ledger_refuses_without_recording_review(self):
        result = self.run_review()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("author ledger is missing", result.stderr)
        self.assertFalse(self.ledger.exists())
        self.assertFalse((self.clone / ".worktrees/pr12-review").exists())
        self.assertFalse(self.state.exists())
        self.assertFalse((self.root / "worker.env").exists())

    def test_reviewer_matching_author_session_refuses(self):
        self.author(f"reviewer:review:reviewer:product:pr12:{self.head[:8]}")
        result = self.run_review()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("self-review", result.stderr)

    def test_security_second_read_uses_security_lane_distinct_id_and_runs_ticket_check(self):
        self.author()
        first = self.run_review()
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.run_review(None, "--kind", "security")
        self.assertEqual(second.returncode, 0, second.stderr)
        rows = self.rows()
        review = next(row for row in rows if row["kind"] == "review")
        security = next(row for row in rows if row["kind"] == "security")
        self.assertEqual(security["head"], self.head)
        self.assertEqual(security["lane"], "security")
        self.assertEqual(security["author"], "author-session")
        self.assertIn("security", security["reviewer"])
        self.assertNotEqual(security["reviewer"], review["reviewer"])
        self.assertNotEqual(security["reviewer"], security["author"])
        self.assertEqual(security["verdict"], "PASS")
        self.assertTrue(self.check_marker.exists())
        self.assertEqual(self.check_marker.read_text().strip(),
                         str((self.clone / ".worktrees/pr12-review").resolve()))
        self.assertFalse((self.clone / ".worktrees/pr12-review").exists())
        worker_env = dict(line.split("=", 1) for line in (self.root / "worker.env").read_text().splitlines())
        self.assertEqual(worker_env["COO_LANE"], "security")

    def test_security_second_read_accepts_explicit_allowed_lane(self):
        self.author()
        result = self.run_review(None, "--kind", "security", "--lane", "security")
        self.assertEqual(result.returncode, 0, result.stderr)
        security = next(row for row in self.rows() if row["kind"] == "security")
        self.assertEqual(security["lane"], "security")

    def test_security_second_read_refuses_disallowed_lane(self):
        self.author()
        result = self.run_review(None, "--kind", "security", "--lane", "reviewer")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not allowed by lanes.security_lanes", result.stderr)
        self.assertFalse(any(row["kind"] == "security" for row in self.rows()))
        self.assertFalse((self.root / "worker.env").exists())

    def test_security_second_read_refuses_when_no_security_lane_configured(self):
        self.author()
        self.config.write_text(self.config.read_text().replace('security_lanes=["security"]\n', ""))
        result = self.run_review(None, "--kind", "security")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no security lane configured", result.stderr)
        self.assertFalse(any(row["kind"] == "security" for row in self.rows()))
        self.assertFalse((self.root / "worker.env").exists())

    def test_security_second_read_refuses_failing_ticket_check_and_cleans_worktree(self):
        self.author()
        self.set_ticket(check="exit 1")
        result = self.run_review(None, "--kind", "security")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ticket check failed", result.stderr)
        self.assertFalse(any(row["kind"] == "security" for row in self.rows()))
        self.assertFalse((self.clone / ".worktrees/pr12-review").exists())

    def test_security_second_read_refuses_missing_check_command(self):
        self.author()
        self.set_ticket(drop_check=True)
        result = self.run_review(None, "--kind", "security")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("linked ticket spec is missing", result.stderr)
        self.assertIn("missing field check", result.stderr)
        self.assertFalse(any(row["kind"] == "security" for row in self.rows()))
        self.assertFalse((self.clone / ".worktrees/pr12-review").exists())

    def test_security_second_read_refuses_missing_spec(self):
        self.author()
        self.set_ticket(body="no spec here")
        result = self.run_review(None, "--kind", "security")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("linked ticket spec is missing", result.stderr)
        self.assertFalse(any(row["kind"] == "security" for row in self.rows()))
        self.assertFalse((self.clone / ".worktrees/pr12-review").exists())

    def test_invalid_kind_is_refused(self):
        self.author()
        result = self.run_review(None, "--kind", "other")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--kind must be review or security", result.stderr)
        self.assertFalse((self.root / "worker.env").exists())

    def test_fail_and_inconclusive_are_recorded_and_return_nonzero(self):
        self.author()
        for verdict in ("FAIL", "INCONCLUSIVE"):
            result = self.run_review({"REVIEW_VERDICT": verdict})
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(f"recorded {verdict}", result.stderr)
        self.assertEqual([r["verdict"] for r in self.rows() if r["kind"] == "review"], ["FAIL", "INCONCLUSIVE"])

    def test_wrong_head_records_nothing(self):
        self.author()
        result = self.run_review({"REVIEW_HEAD": "b" * 40})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("nothing recorded", result.stderr)
        self.assertFalse(any(row["kind"] == "review" for row in self.rows()))

    def test_missing_reviewer_command_is_clear(self):
        self.author()
        self.config.write_text(self.config.read_text().replace('reviewer="COO_PROMPT=', 'reviewer=""\n# COO_PROMPT='))
        result = self.run_review()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reviewer lane command is not configured", result.stderr)

    def test_existing_review_folder_is_refused_without_removal(self):
        self.author()
        folder = self.clone / ".worktrees/pr12-review"
        folder.mkdir(parents=True)
        (folder / "keep.txt").write_text("keep")
        result = self.run_review()
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((folder / "keep.txt").exists())

    def test_existing_clean_review_worktree_is_removed_and_recreated(self):
        self.author()
        folder = self.clone / ".worktrees/pr12-review"
        folder.parent.mkdir()
        call("git", "-C", str(self.clone), "worktree", "add", "--detach", str(folder), self.head).check_returncode()
        result = self.run_review()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(folder.exists())


if __name__ == "__main__":
    unittest.main()
