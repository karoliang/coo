import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from tier import classify

class TierTests(unittest.TestCase):
    def t(self, paths, **k): return classify(paths, **k)[0]
    def test_docs_and_tests_are_A(self):
        self.assertEqual(self.t(["README.md"]), "A"); self.assertEqual(self.t(["docs/x.md", "tests/test_a.py"]), "A")
    def test_four_docs_is_B(self): self.assertEqual(self.t([f"docs/{i}.md" for i in range(4)]), "B")
    def test_code_under_docs_is_B(self): self.assertEqual(self.t(["docs/build.py"]), "B")
    def test_normal_code_B(self): self.assertEqual(self.t(["src/app.py"]), "B")
    def test_C_classes(self):
        for p in ["db/migrations/001.sql", "src/auth/login.py", "src/billing/x.py", "docs/legal/terms.md", ".env", "keys/server.pem",
                  ".github/workflows/ci.yml", "package.json", "netlify.toml", "tools/tier.py"]:
            self.assertEqual(self.t([p]), "C", p)
    def test_highest_wins(self): self.assertEqual(self.t(["docs/a.md", "src/auth/x.py"]), "C")
    def test_repo_glob(self): self.assertEqual(self.t(["infra/main.tf"], repo_globs=["infra/**"]), "C")
    def test_empty_is_B(self): self.assertEqual(self.t([]), "B")

if __name__ == "__main__": unittest.main()
