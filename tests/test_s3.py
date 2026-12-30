import unittest
from helpers import load
import coo_lib, coo_ledger

AF = load("coo-allowed-files"); PL = load("coo-pipeline")
TRUST = coo_lib.trusted
SPEC = "```\ntask_class: CAN\ntier: B\nallowed_files: src/a.py\ncheck: true\nexpect: ok\n```"
PR = {"body": "Closes #5", "title": "t", "files": [{"path": "src/a.py"}], "changedFiles": 1}

class AllowedFilesTests(unittest.TestCase):
    def ev(self, pr=PR, issue=None, trust=TRUST):
        return AF.evaluate(pr, lambda n: issue if issue is not None else {"body": SPEC, "authorAssociation": "OWNER", "labels": []}, trust)[0]
    def test_ok(self): self.assertEqual(self.ev(), 0)
    def test_outside(self): self.assertEqual(self.ev({**PR, "files": [{"path": "src/b.py"}]}), 5)
    def test_untrusted_ticket_refused(self): self.assertEqual(self.ev(issue={"body": SPEC, "authorAssociation": "NONE", "labels": []}), 3)
    def test_label_trusts_ticket(self): self.assertEqual(self.ev(issue={"body": SPEC, "authorAssociation": "NONE", "labels": [{"name": "coo-approved"}]}), 0)
    def test_truncated_or_unknown_count_refused(self):
        self.assertEqual(self.ev({**PR, "changedFiles": 150}), 3); self.assertEqual(self.ev({k: v for k, v in PR.items() if k != "changedFiles"}), 3)
    def test_no_ticket_or_spec(self):
        self.assertEqual(self.ev({**PR, "body": "none"}), 3); self.assertEqual(self.ev(issue={"body": "x", "authorAssociation": "OWNER"}), 3)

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
