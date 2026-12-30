import json, os, unittest
from helpers import load
from spec import parse_spec, allowed
import coo_lib

GOOD = "text\n```\ntask_class: CAN\ntier: B\nallowed_files: src/a.py, tests/test_a.py (new)\ncheck: pytest tests/test_a.py\nexpect: passes\nsplit: none\n```\n"
FX = json.load(open(os.path.join(os.path.dirname(__file__), "fixture.json")))
TRUST = lambda i: coo_lib.trusted(i)

class SpecTests(unittest.TestCase):
    def test_good(self):
        s, e = parse_spec(GOOD, {"src/a.py", "tests/x"}); self.assertIsNone(e)
        self.assertEqual(s["files"], ["src/a.py", "tests/test_a.py"]); self.assertEqual(s["tier"], "B"); self.assertEqual(s["split"], [])
    def test_missing_path(self): self.assertIn("not on main", parse_spec(GOOD, {"other"})[1])
    def test_missing_field(self): self.assertIn("missing field", parse_spec("```\ntask_class: CAN\ntier: A\n```")[1])
    def test_no_block(self): self.assertIsNotNone(parse_spec("nothing")[1])
    def test_too_many(self):
        t = GOOD.replace("src/a.py, tests/test_a.py (new)", ", ".join(f"f{i}.py" for i in range(9))); self.assertIn("more than", parse_spec(t)[1])
    def test_allowed(self): self.assertTrue(allowed("src/a.py", ["src/a.py"])); self.assertFalse(allowed("src/b.py", ["src/a.py"]))

class PlanTests(unittest.TestCase):
    def test_autofill_plan(self):
        m = load("coo-autofill")
        todo, why = m.plan(FX["issues"], FX["open_prs"], FX["merged_prs"], FX["workers"], 5, 3, set(), 0, 2, TRUST)
        self.assertEqual(todo, [1, 2, 8]); self.assertEqual(why[3], "live worker"); self.assertEqual(why[4], "open or merged PR")
        self.assertEqual(why[7], "untrusted author")        # a stranger's ready label is not enough
    def test_pipeline_candidates(self):
        m = load("coo-pipeline")
        self.assertEqual([i["number"] for i in m.spec_candidates(FX["issues"], FX["open_prs"], {}, FX["workers"], TRUST)], [5])
    def test_rework_skips_workflow_prs(self):
        m = load("coo-pipeline"); pr = {"files": [{"path": ".github/workflows/ci.yml"}], "statusCheckRollup": [{"name": "build", "conclusion": "FAILURE", "completedAt": "2020-01-01T00:00:00Z"}]}
        self.assertEqual(m.rework_due(pr, ["build"], 2e9, 1800, {}, True), [])
        pr["files"] = [{"path": "src/a.py"}]; self.assertEqual(len(m.rework_due(pr, ["build"], 2e9, 1800, {}, True)), 1)

class TrustTests(unittest.TestCase):
    def test_associations(self):
        for a in ("OWNER", "MEMBER", "COLLABORATOR"): self.assertTrue(coo_lib.trusted({"author_association": a}))
        for a in ("NONE", "CONTRIBUTOR", "FIRST_TIMER", "", None): self.assertFalse(coo_lib.trusted({"author_association": a}))
        self.assertFalse(coo_lib.trusted({}))
    def test_label_and_custom_label(self):
        i = {"author_association": "NONE", "labels": [{"name": "coo-approved"}]}
        self.assertTrue(coo_lib.trusted(i)); self.assertFalse(coo_lib.trusted(i, label="other")); self.assertFalse(coo_lib.trusted(i, label=""))

class RedactTests(unittest.TestCase):
    def test_redact(self):
        self.assertIn("[REDACTED]", coo_lib.redact("api_key = abc123")); self.assertNotIn("abc123", coo_lib.redact("password: abc123"))
        self.assertIn("[REDACTED]", coo_lib.redact("x" * 45)); self.assertEqual(coo_lib.redact(None), "")
        self.assertEqual(coo_lib.redact("plain text"), "plain text")

if __name__ == "__main__": unittest.main()
