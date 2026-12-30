import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO = ROOT / "tools" / "coo-demo.py"


class DemoTests(unittest.TestCase):
    def run_demo(self, *args):
        with tempfile.TemporaryDirectory() as temp:
            work = pathlib.Path(temp)
            sentinel = work / "keep.txt"
            sentinel.write_text("outside the demo folder\n", encoding="utf-8")
            env = os.environ.copy()
            env["TMPDIR"] = str(work)
            result = subprocess.run(
                [sys.executable, str(DEMO), *args],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(sorted(path.name for path in work.iterdir()), ["keep.txt"])
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "outside the demo folder\n")
            return result.stdout

    def test_demo_runs_the_good_loop(self):
        output = self.run_demo()
        for step in ("1. Ticket:", "2. Author:", "3. Checks:", "4. Review:", "5. Merge:"):
            self.assertIn(step, output)
        self.assertIn("def farewell(name):", output)
        self.assertIn("ticket spec allowed_files: app.py", output)
        self.assertIn("required checks: build, test green", output)
        self.assertIn("review: PASS at the exact head from a reviewer other than the author", output)
        self.assertIn("merge: squash into main", output)
        self.assertNotIn("Refused:", output)

    def test_demo_refuses_a_bad_change(self):
        output = self.run_demo("--bad-change")
        self.assertIn("3. Checks: ran python3 -m unittest; it failed", output)
        self.assertIn("Refused: coo-ship did not merge pull request #1 because the required checks are not green.", output)
        self.assertNotIn("4. Review:", output)
        self.assertNotIn("5. Merge:", output)
        self.assertIn("required checks: not green", output)

    def test_readme_first_screen_and_links(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        positions = [readme.index(heading) for heading in ("## Try it", "## Set it up", "## How do I ...", "## Help")]
        self.assertEqual(positions, sorted(positions))
        mermaid = readme.split("```mermaid", 1)[1].split("```", 1)[0]
        for word in ("Ticket", "Author", "Checks", "Review", "Merge"):
            self.assertIn(word, mermaid)
        try_it = readme.split("## Try it", 1)[1].split("```bash", 1)[1].split("```", 1)[0]
        self.assertEqual(try_it.strip().splitlines(), [
            "git clone https://github.com/karoliang/coo.git",
            "cd coo",
            "python3 tools/coo-demo.py",
        ])
        self.assertIn("python3 tools/coo-demo.py --bad-change", readme)
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", readme):
            if target.startswith(("http://", "https://", "#")):
                continue
            self.assertTrue((ROOT / target.split("#", 1)[0]).exists(), target)


if __name__ == "__main__":
    unittest.main()
