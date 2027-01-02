import json, subprocess, unittest
from unittest.mock import patch
from helpers import load
import coo_lib, coo_ledger

AF = load("coo-allowed-files"); PL = load("coo-pipeline")
TRUST = coo_lib.trusted
SPEC = "```\ntask_class: CAN\ntier: B\nallowed_files: src/a.py\ncheck: true\nexpect: ok\n```"
PR = {"body": "Closes #5", "title": "t", "files": [{"path": "src/a.py"}], "changedFiles": 1}

class AllowedFilesTests(unittest.TestCase):
    def result(self, pr=PR, issue=None, trust=TRUST, required=None, advisory_suffix=""):
        return AF.evaluate(pr, lambda n: issue if issue is not None else {"body": SPEC, "authorAssociation": "OWNER", "labels": []}, trust, required, advisory_suffix)
    def ev(self, pr=PR, issue=None, trust=TRUST, required=None):
        return self.result(pr, issue, trust, required)[0]
    def test_ok(self): self.assertEqual(self.ev(), 0)
    def test_outside(self): self.assertEqual(self.ev({**PR, "files": [{"path": "src/b.py"}]}), 5)
    def test_untrusted_ticket_refused(self): self.assertEqual(self.ev(issue={"body": SPEC, "authorAssociation": "NONE", "labels": []}), 3)
    def test_label_trusts_ticket(self): self.assertEqual(self.ev(issue={"body": SPEC, "authorAssociation": "NONE", "labels": [{"name": "coo-approved"}]}), 0)
    def test_truncated_or_unknown_count_refused(self):
        self.assertEqual(self.ev({**PR, "changedFiles": 150}), 3); self.assertEqual(self.ev({k: v for k, v in PR.items() if k != "changedFiles"}), 3)
    def test_no_ticket_or_spec(self):
        self.assertEqual(self.ev({**PR, "body": "none"}), 3); self.assertEqual(self.ev(issue={"body": "x", "authorAssociation": "OWNER"}), 3)
    def test_zero_changed_files_refused(self):
        rc, msg = self.result({**PR, "files": [], "changedFiles": 0})
        self.assertEqual(rc, 4); self.assertIn("no changed files", msg)
        rc, msg = self.result({**PR, "files": [{"path": "src/a.py"}], "changedFiles": 0})
        self.assertEqual(rc, 4); self.assertIn("no changed files", msg)
        rc, msg = self.result({**PR, "files": [], "changedFiles": 0}, required=["build"])
        self.assertEqual(rc, 4); self.assertIn("no changed files", msg)
    def test_empty_file_list_with_nonzero_count_refused(self):
        rc, msg = self.result({**PR, "files": [], "changedFiles": 1})
        self.assertEqual(rc, 3); self.assertIn("truncated", msg)
    def test_failing_required_check_refused(self):
        pr = {**PR, "statusCheckRollup": [{"name": "build", "conclusion": "FAILURE"}]}
        rc, msg = self.result(pr, required=["build"])
        self.assertEqual(rc, 6); self.assertIn("checks not green", msg)
    def test_missing_required_check_refused(self):
        pr = {**PR, "statusCheckRollup": [{"name": "build", "conclusion": "SUCCESS"}]}
        rc, msg = self.result(pr, required=["build", "test"])
        self.assertEqual(rc, 6); self.assertIn("test (missing)", msg)
    def test_pending_required_check_refused(self):
        pr = {**PR, "statusCheckRollup": [{"name": "build", "state": "PENDING"}]}
        rc, msg = self.result(pr, required=["build"])
        self.assertEqual(rc, 6); self.assertIn("build", msg)
    def test_no_check_result_refused(self):
        pr = {**PR, "statusCheckRollup": []}
        rc, msg = self.result(pr, required=[])
        self.assertEqual(rc, 6); self.assertIn("no checks reported", msg)
    def test_green_checks_inside_allowed_files_pass(self):
        pr = {**PR, "statusCheckRollup": [{"name": "build", "conclusion": "SUCCESS"}]}
        self.assertEqual(self.result(pr, required=["build"])[0], 0)
    def test_failing_advisory_check_ignored_when_required_empty(self):
        pr = {**PR, "statusCheckRollup": [{"name": "build", "conclusion": "SUCCESS"}, {"name": "lint [advisory]", "conclusion": "FAILURE"}]}
        rc, msg = self.result(pr, required=[], advisory_suffix="[advisory]")
        self.assertEqual(rc, 0, msg)
    def test_failing_non_advisory_check_refused_when_required_empty(self):
        pr = {**PR, "statusCheckRollup": [{"name": "build", "conclusion": "SUCCESS"}, {"name": "lint", "conclusion": "FAILURE"}]}
        rc, msg = self.result(pr, required=[], advisory_suffix="[advisory]")
        self.assertEqual(rc, 6); self.assertIn("checks not green: lint", msg)

class RequiredNamesTests(unittest.TestCase):
    def test_protection_contexts_used_when_present(self):
        cfg = {"checks": {"required_fallback": ["fallback"]}}
        ok = subprocess.CompletedProcess(["gh", "api"], 0, json.dumps({"required_status_checks": {"contexts": ["build", "lint"]}}), "")
        with patch.object(AF.coo_lib, "sh", return_value=ok):
            self.assertEqual(AF.required_names(cfg, "example/repo"), ["build", "lint"])
    def test_bad_protection_json_falls_back(self):
        cfg = {"checks": {"required_fallback": ["build"]}}
        for out in ("not json", json.dumps({}), json.dumps({"required_status_checks": {"contexts": None}})):
            with self.subTest(out=out):
                bad = subprocess.CompletedProcess(["gh", "api"], 0, out, "")
                with patch.object(AF.coo_lib, "sh", return_value=bad):
                    self.assertEqual(AF.required_names(cfg, "example/repo"), ["build"])

class ReworkTrustTests(unittest.TestCase):
    def test_pr_trusted(self):
        ok = {"isCrossRepository": False, "authorAssociation": "MEMBER"}
        self.assertTrue(PL.pr_trusted(ok, TRUST))
        self.assertFalse(PL.pr_trusted({**ok, "isCrossRepository": True}, TRUST))        # fork PR with a lookalike branch name
        self.assertFalse(PL.pr_trusted({"authorAssociation": "MEMBER"}, TRUST))           # field missing: fail closed
        self.assertFalse(PL.pr_trusted({**ok, "authorAssociation": "CONTRIBUTOR"}, TRUST))
    def test_trust_argument_is_required(self):
        with self.assertRaises(TypeError): PL.spec_candidates([], [], {}, [])
        with self.assertRaises(TypeError): load("coo-autofill").plan([], [], [], [], 1, 1, set(), 0, 1)

class LedgerLaneTests(unittest.TestCase):
    def test_security_without_lanes_refused(self):
        import tempfile
        from helpers import cfg_for
        cfg = cfg_for(tempfile.mkdtemp()); coo_ledger.record_author(cfg, "r", "o/i1", "a")
        ok, why = coo_ledger.check(cfg, "r", "a" * 40, "o/i1", ("review", "security"), seclanes=set()); self.assertFalse(ok); self.assertIn("security lane", why)

if __name__ == "__main__": unittest.main()
