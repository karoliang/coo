import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import cfg_for  # also puts tools/ on sys.path
import coo_launches


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "coo-autofill.py"
SPEC = importlib.util.spec_from_file_location("coo_autofill", SCRIPT)
AUTOFILL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUTOFILL)

ISSUE_BODY = "```\ntask_class: CAN\ntier: B\nallowed_files: src/a.py\ncheck: true\nexpect: ok\n```\n"
ISSUE = {"number": 1, "title": "Fix", "body": ISSUE_BODY, "labels": [{"name": "lane-claimed"}],
         "author_association": "OWNER"}
GOOD_PR = {"number": 9, "headRefName": "your-org/issue1", "title": "Fix #1", "body": "Closes #1",
           "files": [{"path": "src/a.py"}], "changedFiles": 1,
           "statusCheckRollup": [{"name": "build", "conclusion": "SUCCESS"}]}
EMPTY_PR = {"number": 9, "headRefName": "your-org/issue1", "title": "Fix #1", "body": "Closes #1",
            "files": [], "changedFiles": 0, "statusCheckRollup": []}


def setup_retry(tmp):
    cfg = cfg_for(tmp)
    cfg["lanes"] = {"author_lane": "author", "author_lane_big": "author-big"}
    work = os.path.join(cfg["site"]["state_dir"], "product-a", "work")
    os.makedirs(work)
    Path(work, "issue1-autofill-prompt.md").write_text("initial prompt\n")
    return cfg


class AutofillTests(unittest.TestCase):
    def test_empty_issues_prints_run_again_hint(self):
        messages = []

        AUTOFILL.log_empty_ready("product", [], messages.append)

        self.assertEqual(len(messages), 1)
        self.assertIn("just created? run again in 10 seconds", messages[0])

    def test_non_empty_issues_does_not_print_run_again_hint(self):
        messages = []

        AUTOFILL.log_empty_ready("product", [{"number": 1}], messages.append)

        self.assertEqual(messages, [])

    def test_failed_fetch_does_not_print_run_again_hint(self):
        messages = []

        AUTOFILL.log_empty_ready("product", None, messages.append)

        self.assertEqual(messages, [])

    def test_plan_empty_pr_is_not_taken_with_finished_check(self):
        issue = {"number": 1, "title": "Fix", "body": ISSUE_BODY,
                 "labels": [{"name": "ready-for-author"}], "author_association": "OWNER"}
        todo, why = AUTOFILL.plan([issue], [EMPTY_PR], [], [], 5, 3, set(), 0, 2, lambda i: True, ["build"])
        self.assertEqual(todo, [1])
        self.assertNotIn(1, why)
        todo, why = AUTOFILL.plan([issue], [GOOD_PR], [], [], 5, 3, set(), 0, 2, lambda i: True, ["build"])
        self.assertEqual(todo, [])
        self.assertEqual(why[1], "open or merged PR")

    def test_plan_legacy_call_still_takes_referenced_pr(self):
        issue = {"number": 1, "title": "Fix", "body": "", "labels": [{"name": "ready-for-author"}],
                 "author_association": "OWNER"}
        pr = {"headRefName": "your-org/issue1", "title": "", "body": ""}
        todo, why = AUTOFILL.plan([issue], [pr], [], [], 5, 3, set(), 0, 2, lambda i: True)
        self.assertEqual(todo, [])
        self.assertEqual(why[1], "open or merged PR")

    def test_empty_pr_is_retried_and_recorded_as_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = setup_retry(tmp)
            with patch.object(AUTOFILL.coo_lib, "gh_json", return_value=[ISSUE]), \
                 patch.object(AUTOFILL.coo_lib, "sh", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                 patch.object(AUTOFILL.coo_lib, "spawn", return_value=(0, "ok")) as spawn, \
                 patch.object(AUTOFILL.coo_ledger, "record_author") as record_author:
                AUTOFILL.retry_pass(cfg, "product-a", "your-org/product-a", [], [EMPTY_PR], [], lambda m: None,
                                    lambda i: True, ["build"])
            spawn.assert_called_once()
            record_author.assert_called_once()
            rows = coo_launches.read(coo_launches.path(cfg))
            outcomes = [r for r in rows if r.get("ev") == "outcome"]
            self.assertEqual(len(outcomes), 1)
            self.assertEqual(outcomes[0]["outcome"], "failed")
            self.assertIn("no changed files", outcomes[0]["reason"])
            self.assertEqual(outcomes[0]["pr"], 9)
            state = json.loads(Path(cfg["site"]["state_dir"], "autofill-state-product-a.json").read_text())
            self.assertEqual(state["1"]["attempts"], 2)

    def test_third_failed_attempt_labels_lane_failed_with_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = setup_retry(tmp)
            state_path = Path(cfg["site"]["state_dir"], "autofill-state-product-a.json")
            state_path.write_text(json.dumps({"1": {"attempts": 3, "t": 0}}))
            with patch.object(AUTOFILL.coo_lib, "gh_json", return_value=[ISSUE]), \
                 patch.object(AUTOFILL.coo_lib, "sh", return_value=subprocess.CompletedProcess([], 0, "", "")) as sh, \
                 patch.object(AUTOFILL.coo_lib, "spawn") as spawn, \
                 patch.object(AUTOFILL.coo_lib, "note") as note, \
                 patch.object(AUTOFILL.coo_ledger, "record_author") as record_author:
                AUTOFILL.retry_pass(cfg, "product-a", "your-org/product-a", [], [EMPTY_PR], [], lambda m: None,
                                    lambda i: True, ["build"])
            spawn.assert_not_called()
            record_author.assert_not_called()
            edit_calls = [c.args[0] for c in sh.call_args_list if "lane-failed" in c.args[0]]
            self.assertEqual(len(edit_calls), 1)
            note.assert_called_once()
            note_text = note.call_args.args[3]
            self.assertIn("failed the finished-job check", note_text)
            self.assertIn("no changed files", note_text)
            rows = coo_launches.read(coo_launches.path(cfg))
            outcomes = [r for r in rows if r.get("ev") == "outcome"]
            self.assertEqual(outcomes[-1]["outcome"], "failed")

    def test_passing_pr_is_pr_opened_and_not_retried(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = setup_retry(tmp)
            with patch.object(AUTOFILL.coo_lib, "gh_json", return_value=[ISSUE]), \
                 patch.object(AUTOFILL.coo_lib, "sh", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                 patch.object(AUTOFILL.coo_lib, "spawn") as spawn, \
                 patch.object(AUTOFILL.coo_lib, "note") as note:
                for _ in range(2):
                    AUTOFILL.retry_pass(cfg, "product-a", "your-org/product-a", [], [GOOD_PR], [],
                                        lambda m: None, lambda i: True, ["build"])
            spawn.assert_not_called()
            note.assert_not_called()
            rows = coo_launches.read(coo_launches.path(cfg))
            outcomes = [r for r in rows if r.get("ev") == "outcome"]
            self.assertEqual(len(outcomes), 1)
            self.assertEqual(outcomes[0]["outcome"], "pr_opened")
            self.assertEqual(outcomes[0]["pr"], 9)

    def test_no_pr_and_no_changes_records_no_change_and_retries(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = setup_retry(tmp)
            no_branch = subprocess.CompletedProcess([], 128, "", "not a repo")
            with patch.object(AUTOFILL.coo_lib, "gh_json", return_value=[ISSUE]), \
                 patch.object(AUTOFILL.coo_lib, "sh", return_value=no_branch), \
                 patch.object(AUTOFILL.coo_lib, "spawn", return_value=(0, "ok")) as spawn, \
                 patch.object(AUTOFILL.coo_ledger, "record_author"):
                AUTOFILL.retry_pass(cfg, "product-a", "your-org/product-a", [], [], [], lambda m: None,
                                    lambda i: True, ["build"])
            spawn.assert_called_once()
            rows = coo_launches.read(coo_launches.path(cfg))
            outcomes = [r for r in rows if r.get("ev") == "outcome"]
            self.assertEqual(outcomes[-1]["outcome"], "no_change")

    def test_no_pr_with_branch_changes_records_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = setup_retry(tmp)
            changed = subprocess.CompletedProcess([], 0, "1\n", "")
            with patch.object(AUTOFILL.coo_lib, "gh_json", return_value=[ISSUE]), \
                 patch.object(AUTOFILL.coo_lib, "sh", return_value=changed), \
                 patch.object(AUTOFILL.coo_lib, "spawn", return_value=(0, "ok")) as spawn, \
                 patch.object(AUTOFILL.coo_ledger, "record_author"):
                AUTOFILL.retry_pass(cfg, "product-a", "your-org/product-a", [], [], [], lambda m: None,
                                    lambda i: True, ["build"])
            spawn.assert_called_once()
            rows = coo_launches.read(coo_launches.path(cfg))
            outcomes = [r for r in rows if r.get("ev") == "outcome"]
            self.assertEqual(outcomes[-1]["outcome"], "failed")
            self.assertEqual(outcomes[-1]["reason"], "no PR")

    def test_missing_or_unwritable_ledger_never_breaks_autofill(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = setup_retry(tmp)
            cfg["site"]["launches_file"] = tmp   # an existing directory cannot be opened as a file
            with patch.object(AUTOFILL.coo_lib, "gh_json", return_value=[ISSUE]), \
                 patch.object(AUTOFILL.coo_lib, "sh", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                 patch.object(AUTOFILL.coo_lib, "spawn", return_value=(0, "ok")) as spawn, \
                 patch.object(AUTOFILL.coo_ledger, "record_author"):
                AUTOFILL.retry_pass(cfg, "product-a", "your-org/product-a", [], [EMPTY_PR], [], lambda m: None,
                                    lambda i: True, ["build"])
            spawn.assert_called_once()
            state = json.loads(Path(cfg["site"]["state_dir"], "autofill-state-product-a.json").read_text())
            self.assertEqual(state["1"]["attempts"], 2)

    def test_branch_changed_reads_commit_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = setup_retry(tmp)
            with patch.object(AUTOFILL.coo_lib, "sh", return_value=subprocess.CompletedProcess([], 0, "2\n", "")):
                self.assertTrue(AUTOFILL.branch_changed(cfg, "product-a", "issue1"))
            with patch.object(AUTOFILL.coo_lib, "sh", return_value=subprocess.CompletedProcess([], 128, "", "missing")):
                self.assertFalse(AUTOFILL.branch_changed(cfg, "product-a", "issue1"))


if __name__ == "__main__":
    unittest.main()
