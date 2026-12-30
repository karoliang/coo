import os, tempfile, unittest
from helpers import cfg_for
import coo_ledger as L

H = "a" * 40

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.cfg = cfg_for(self.tmp)
    def out(self, verdict="PASS", head=H):
        p = os.path.join(self.tmp, f"o{len(os.listdir(self.tmp))}.txt"); open(p, "w").write(f"review\nverdict: {verdict} {head}\n"); return p
    def rec(self, reviewer="rev1", author="auth1", kind="review", **k):
        return L.record_verdict(self.cfg, "r", "5", H, k.get("lane", "reviewer"), reviewer, author, k.get("out") or self.out(), kind)
    def check(self, kinds=("review",), ref="org/issue5", **k): return L.check(self.cfg, "r", H, ref, kinds, **k)

    def test_self_review_refused_in_code(self):
        with self.assertRaises(ValueError): self.rec(reviewer="Auth1", author="auth1")
    def test_missing_ids_refused(self):
        with self.assertRaises(ValueError): self.rec(reviewer="", author="a")
    def test_no_recorded_author_refuses(self):
        self.rec(); self.assertFalse(self.check()[0])
    def test_pass_with_independent_reviewer(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); self.rec(); self.assertTrue(self.check()[0])
    def test_reviewer_who_is_a_recorded_author_does_not_count(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); L.record_author(self.cfg, "r", "org/issue5", "rev1")  # lineage author
        self.rec(reviewer="rev1", author="someone"); self.assertFalse(self.check()[0])
    def test_wrong_head_in_output_refused(self):
        with self.assertRaises(ValueError): self.rec(out=self.out(head="b" * 40))
    def test_fail_blocks(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); self.rec(); self.rec(reviewer="rev2", out=self.out("FAIL")); self.assertFalse(self.check()[0])
    def test_tier_c_needs_security_verdict(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); self.rec()
        self.assertFalse(self.check(("review", "security"), seclanes={"reviewer"})[0])
        self.rec(reviewer="sec1", kind="security"); self.assertTrue(self.check(("review", "security"), seclanes={"reviewer"})[0])
    def test_security_note_word_is_not_a_gate(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); self.rec(); self.assertFalse(self.check(("security",))[0])
    def test_lane_filter(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); self.rec(lane="other"); self.assertFalse(self.check(lanes={"reviewer"})[0])
    def test_forged_row_without_output_is_not_trusted(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1")
        L.append(self.cfg, {"kind": "review", "repo": "r", "head": H, "verdict": "PASS", "reviewer": "x", "author": "auth1", "out": "/nonexistent", "ts": "2999"})
        self.assertFalse(self.check()[0])

if __name__ == "__main__": unittest.main()
