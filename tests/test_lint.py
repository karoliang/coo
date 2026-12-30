import os, subprocess, tempfile, unittest
from helpers import load

L = load("coo-lint-repo"); ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HOME = "/Us" + "ers/" + "someone"          # assembled at run time so this file is not itself a hit
EMAIL = "me" + "@" + "corp.example" + ".net"

def git(d, *a): subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=coo@example.invalid", *a], check=True, capture_output=True)

class LintTests(unittest.TestCase):
    def test_denylist_catches_generic_shapes(self):
        pats = L.patterns(os.path.join(ROOT, ".github", "private-denylist.txt"))
        for bad in (HOME + "/x", "host.tail1234" + ".ts" + ".net", "10." + "1.2.3", EMAIL, "sk_" + "live_" + "a" * 12, "AKIA" + "A" * 16):
            self.assertTrue(L.scan_text(bad, pats), bad)
        for ok in ("coo@example.invalid", "x@users.noreply.github.com", "your-org/product-a", "$HOME/src", "version 1.2.3"):
            self.assertFalse(L.scan_text(ok, pats), ok)
    def test_line_limits(self):
        self.assertEqual(L.line_limit("tools/x.py"), 400); self.assertEqual(L.line_limit("skills/ceo/SKILL.md"), 150)
        self.assertEqual(L.line_limit("docs/a.md"), 200); self.assertEqual(L.line_limit("README.md"), 200); self.assertIsNone(L.line_limit("tests/t.py"))
    def test_this_repo_is_clean(self): self.assertEqual(L.lint(os.path.abspath(ROOT)), [])
    def test_findings_in_a_scratch_repo(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, ".github")); git(d, "init", "-q")
        for rel, txt in {".github/private-denylist.txt": "secretword\n", ".github/allowed-authors.txt": "coo@example.invalid\n", "README.md": "ok\n",
                         "docs/a.md": "has secretword here\n", "extra.txt": "x\n", "VERSION": "1.0\n", "CHANGELOG.md": "# c\n",
                         "docs/b.md": "dash — here\n"}.items():
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True); open(os.path.join(d, rel), "w").write(txt)
        git(d, "add", "-A"); git(d, "commit", "-qm", "x"); git(d, "commit", "-q", "--allow-empty", f"--author=Z <{EMAIL}>", "-m", "y")
        out = "\n".join(L.lint(d))
        out2 = "\n".join(L.lint(d)); self.assertIn("not in allowed-authors", out2)
        for want in ("docs/a.md:1", "extra.txt: not an allowed root file", "em-dash", "not semver", "not in allowed-authors"): self.assertIn(want, out)

    def test_names_and_commit_messages_are_scanned(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, ".github"))
        git(d, "init", "-q")
        open(os.path.join(d, ".github", "private-denylist.txt"), "w").write("secretword\n"); open(os.path.join(d, ".github", "allowed-authors.txt"), "w").write("coo@example.invalid\n")
        open(os.path.join(d, "secretword-notes.txt"), "w").write("fine\n"); git(d, "add", "-A")
        git(d, "commit", "-qm", "mentions secretword in the message")
        out = "\n".join(L.lint(d)); self.assertIn("file name 'secretword-notes.txt'", out); self.assertIn("commit ", out)
        d2 = tempfile.mkdtemp(); git(d2, "init", "-q"); os.makedirs(os.path.join(d2, ".github"))
        open(os.path.join(d2, ".github", "private-denylist.txt"), "w").write("secretword\n"); open(os.path.join(d2, ".github", "allowed-authors.txt"), "w").write("coo@example.invalid\n")
        git(d2, "add", "-A"); git(d2, "-c", "user.name=secretword", "commit", "-qm", "x"); self.assertIn("commit ", "\n".join(L.lint(d2)))

if __name__ == "__main__": unittest.main()
