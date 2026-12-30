import json, os, tempfile, unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from helpers import cfg_for
import coo_ledger as L

OLD, NEW = "a" * 40, "b" * 40

class CarryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.cfg = cfg_for(self.tmp)
        L.record_author(self.cfg, "r", "org/issue5", "author")
        self.out = os.path.join(self.tmp, "review.out")
        with open(self.out, "w") as f: f.write(f"verdict: PASS {OLD}\n")
        L.record_verdict(self.cfg, "r", "5", OLD, "reviewer", "reviewer", "author", self.out)

    def check(self, head): return L.check(self.cfg, "r", head, "org/issue5", pr="5")

    def test_carry_records_both_heads_and_keeps_source(self):
        L.record_carry(self.cfg, "r", "5", OLD, NEW)
        rows = L.rows(self.cfg)
        self.assertEqual([r["head"] for r in rows if r.get("kind") == "review"], [OLD, NEW])
        self.assertEqual(rows[-1]["carried_from"], OLD)
        self.assertTrue(self.check(NEW)[0])

    def test_carry_for_another_pr_does_not_pass(self):
        L.record_carry(self.cfg, "r", "5", OLD, NEW)
        self.assertFalse(L.check(self.cfg, "r", NEW, "org/issue5", pr="6")[0])

    def test_late_inconclusive_blocks_carry(self):
        L.record_carry(self.cfg, "r", "5", OLD, NEW)
        L.append(self.cfg, {"kind":"review", "repo":"r", "pr":"5", "head":NEW,
            "verdict":"INCONCLUSIVE", "ts":"9999"})
        self.assertFalse(self.check(NEW)[0])

    def test_forged_carry_without_source_or_output_fails(self):
        p = self.cfg["site"]["verdicts_file"]
        with open(p, "a") as f: f.write(json.dumps({"kind":"review", "repo":"r", "pr":"5", "head":NEW,
            "carried_from":"c" * 40, "verdict":"PASS"}) + "\n")
        self.assertFalse(self.check(NEW)[0])

    def test_pure_merge_shape_without_carry_does_not_pass(self):
        self.assertFalse(self.check(NEW)[0])

    def test_carry_refuses_missing_or_tampered_source_output(self):
        with open(self.out, "w") as f: f.write(f"verdict: FAIL {OLD}\n")
        with self.assertRaises(ValueError): L.record_carry(self.cfg, "r", "5", OLD, NEW)

    def test_fail_rules_remain(self):
        fail = os.path.join(self.tmp, "fail.out")
        with open(fail, "w") as f: f.write(f"verdict: FAIL {NEW}\n")
        L.append(self.cfg, {"kind":"review", "repo":"r", "pr":"5", "head":NEW, "lane":"reviewer",
            "reviewer":"reviewer2", "author":"author", "verdict":"FAIL", "out":fail, "ts":"9999"})
        L.record_carry(self.cfg, "r", "5", OLD, NEW)
        self.assertFalse(self.check(NEW)[0])

if __name__ == "__main__": unittest.main()
