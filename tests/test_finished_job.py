import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: F401  (puts tests/ and tools/ on sys.path)
import coo_lib


SPEC = {"files": ["src/a.py", "docs/"]}
TICKET_TEXT = "```\ntask_class: CAN\ntier: B\nallowed_files: src/a.py, docs/\ncheck: true\nexpect: ok\n```\n"


def make_pr(**overrides):
    pr = {
        "number": 7,
        "files": [{"path": "src/a.py"}],
        "changedFiles": 1,
        "statusCheckRollup": [{"name": "build", "conclusion": "SUCCESS"}],
    }
    pr.update(overrides)
    return pr


class FinishedJobTests(unittest.TestCase):
    def test_missing_pr_fails(self):
        for pr in (None, {}):
            ok, reason = coo_lib.finished_job(pr, SPEC, ["build"])
            self.assertFalse(ok)
            self.assertIn("no PR", reason)

    def test_zero_changed_files_fails(self):
        ok, reason = coo_lib.finished_job(make_pr(files=[], changedFiles=0), SPEC, ["build"])
        self.assertFalse(ok)
        self.assertIn("no changed files", reason)

    def test_missing_changed_files_fails(self):
        pr = make_pr()
        del pr["changedFiles"]
        ok, reason = coo_lib.finished_job(pr, SPEC, ["build"])
        self.assertFalse(ok)
        self.assertIn("changedFiles", reason)

    def test_truncated_file_list_fails(self):
        ok, reason = coo_lib.finished_job(make_pr(files=[{"path": "src/a.py"}], changedFiles=2), SPEC, ["build"])
        self.assertFalse(ok)
        self.assertIn("truncated", reason)

    def test_file_outside_allowed_files_fails(self):
        pr = make_pr(files=[{"path": "src/a.py"}, {"path": "src/b.py"}], changedFiles=2)
        ok, reason = coo_lib.finished_job(pr, SPEC, ["build"])
        self.assertFalse(ok)
        self.assertIn("outside allowed_files", reason)
        self.assertIn("src/b.py", reason)

    def test_file_inside_allowed_directory_passes(self):
        pr = make_pr(files=[{"path": "docs/guide.md"}], changedFiles=1)
        ok, reason = coo_lib.finished_job(pr, SPEC, ["build"])
        self.assertTrue(ok, reason)

    def test_missing_required_check_fails(self):
        pr = make_pr(statusCheckRollup=[{"name": "build", "conclusion": "SUCCESS"}])
        ok, reason = coo_lib.finished_job(pr, SPEC, ["build", "test"])
        self.assertFalse(ok)
        self.assertIn("test (missing)", reason)

    def test_pending_required_check_fails(self):
        for check in ({"name": "build", "state": "PENDING"}, {"name": "build", "conclusion": None, "status": "IN_PROGRESS"}):
            ok, reason = coo_lib.finished_job(make_pr(statusCheckRollup=[check]), SPEC, ["build"])
            self.assertFalse(ok)
            self.assertIn("build", reason)

    def test_failing_required_check_fails(self):
        pr = make_pr(statusCheckRollup=[{"name": "build", "conclusion": "FAILURE"}])
        ok, reason = coo_lib.finished_job(pr, SPEC, ["build"])
        self.assertFalse(ok)
        self.assertIn("checks not green", reason)

    def test_matrix_required_check_passes(self):
        pr = make_pr(statusCheckRollup=[{"name": "build (ubuntu, 3.11)", "conclusion": "SUCCESS"}])
        ok, reason = coo_lib.finished_job(pr, SPEC, ["build"])
        self.assertTrue(ok, reason)

    def test_only_required_checks_count(self):
        pr = make_pr(statusCheckRollup=[{"name": "build", "conclusion": "SUCCESS"},
                                        {"name": "extra", "conclusion": "FAILURE"}])
        ok, reason = coo_lib.finished_job(pr, SPEC, ["build"])
        self.assertTrue(ok, reason)

    def test_empty_required_list_requires_a_check_result(self):
        for rollup in ([], None):
            ok, reason = coo_lib.finished_job(make_pr(statusCheckRollup=rollup), SPEC, [])
            self.assertFalse(ok)
            self.assertIn("no checks reported", reason)

    def test_empty_required_list_requires_all_reported_checks_green(self):
        green = [{"name": "build", "conclusion": "SUCCESS"}, {"name": "lint", "conclusion": "SKIPPED"}]
        ok, reason = coo_lib.finished_job(make_pr(statusCheckRollup=green), SPEC, [])
        self.assertTrue(ok, reason)
        for bad in ({"name": "build", "conclusion": "FAILURE"}, {"name": "build", "state": "PENDING"}):
            ok, reason = coo_lib.finished_job(make_pr(statusCheckRollup=[bad]), SPEC, [])
            self.assertFalse(ok)
            self.assertIn("checks not green", reason)

    def test_all_green_passes(self):
        pr = make_pr(statusCheckRollup=[{"name": "build", "conclusion": "SUCCESS"},
                                        {"name": "test", "conclusion": "SUCCESS"}])
        ok, reason = coo_lib.finished_job(pr, SPEC, ["build", "test"])
        self.assertTrue(ok, reason)

    def test_raw_ticket_text_is_parsed(self):
        ok, reason = coo_lib.finished_job(make_pr(), TICKET_TEXT, ["build"])
        self.assertTrue(ok, reason)
        ok, reason = coo_lib.finished_job(make_pr(), "no ticket", ["build"])
        self.assertFalse(ok)
        self.assertIn("no valid ticket spec", reason)

    def test_invalid_ticket_spec_fails(self):
        ok, reason = coo_lib.finished_job(make_pr(), {"files": []}, ["build"])
        self.assertFalse(ok)
        self.assertIn("no valid ticket spec", reason)


if __name__ == "__main__":
    unittest.main()
