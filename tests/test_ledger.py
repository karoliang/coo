import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from helpers import cfg_for
import coo_ledger as L

H = "a" * 40
OLD, NEW = "c" * 40, "d" * 40

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.cfg = cfg_for(self.tmp)
    def out(self, verdict="PASS", head=H):
        p = os.path.join(self.tmp, f"o{len(os.listdir(self.tmp))}.txt"); open(p, "w").write(f"review\nverdict: {verdict} {head}\n"); return p
    def rec(self, reviewer="rev1", author="auth1", kind="review", head=H, **k):
        return L.record_verdict(self.cfg, "r", "5", head, k.get("lane", "reviewer"), reviewer, author, k.get("out") or self.out(head=head), kind)
    def check(self, kinds=("review",), ref="org/issue5", **k): return L.check(self.cfg, "r", H, ref, kinds, **k)
    def tier_c(self, head=H, **k):
        return L.check(self.cfg, "r", head, "org/issue5", ("review", "security"), seclanes={"reviewer"}, **k)
    def carried_pair(self, review_rev, security_rev, **k):
        self.rec(reviewer=review_rev, head=OLD); self.rec(reviewer=security_rev, kind="security", head=OLD)
        L.record_carry(self.cfg, "r", "5", OLD, NEW, "review")
        L.record_carry(self.cfg, "r", "5", OLD, NEW, "security")
        return self.tier_c(head=NEW, pr="5", **k)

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
        self.assertFalse(self.tier_c()[0])
        self.rec(reviewer="sec1", kind="security"); self.assertTrue(self.tier_c()[0])
    def test_tier_c_refuses_one_read(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); self.rec()
        ok, why = self.tier_c()
        self.assertFalse(ok); self.assertIn("no valid PASS security", why)
    def test_tier_c_refuses_same_reviewer_twice(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1")
        for review_rev, security_rev in (("rev1", "rev1"), ("Rev1", "rev1")):
            with self.subTest(review_rev=review_rev, security_rev=security_rev):
                cfg = cfg_for(tempfile.mkdtemp()); self.cfg = cfg
                L.record_author(cfg, "r", "org/issue5", "auth1")
                self.rec(reviewer=review_rev); self.rec(reviewer=security_rev, kind="security")
                ok, why = self.tier_c()
                self.assertFalse(ok); self.assertIn("different reviewer", why); self.assertIn("same reviewer", why)
    def test_tier_c_passes_two_distinct_reviewers(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1")
        self.rec(reviewer="rev1"); self.rec(reviewer="sec1", kind="security")
        self.assertTrue(self.tier_c()[0])
    def test_tier_c_refuses_stale_head_verdict(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1")
        self.rec(reviewer="rev1"); self.rec(reviewer="sec1", kind="security", head="b" * 40)
        ok, why = self.tier_c()
        self.assertFalse(ok); self.assertIn("no valid PASS security", why)
    def test_tier_c_carried_rows_keep_distinctness(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1")
        ok, why = self.carried_pair("rev1", "rev1")
        self.assertFalse(ok); self.assertIn("different reviewer", why)
    def test_tier_c_carried_rows_from_distinct_reviewers_pass(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1")
        ok, why = self.carried_pair("rev1", "sec1")
        self.assertTrue(ok, why)
    def test_tier_c_carried_and_direct_rows_compare_source_reviewers(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1")
        self.rec(reviewer="rev1", head=OLD); L.record_carry(self.cfg, "r", "5", OLD, NEW, "review")
        self.rec(reviewer="rev1", kind="security", head=NEW)
        ok, why = self.tier_c(head=NEW, pr="5")
        self.assertFalse(ok); self.assertIn("different reviewer", why)
    def test_security_note_word_is_not_a_gate(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); self.rec(); self.assertFalse(self.check(("security",))[0])
    def test_lane_filter(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1"); self.rec(lane="other"); self.assertFalse(self.check(lanes={"reviewer"})[0])
    def test_forged_row_without_output_is_not_trusted(self):
        L.record_author(self.cfg, "r", "org/issue5", "auth1")
        L.append(self.cfg, {"kind": "review", "repo": "r", "head": H, "verdict": "PASS", "reviewer": "x", "author": "auth1", "out": "/nonexistent", "ts": "2999"})
        self.assertFalse(self.check()[0])

if __name__ == "__main__": unittest.main()
