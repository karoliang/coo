import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "getting-started.md"
FAKES = ROOT / "tests" / "guide_fakes"


class GettingStartedTests(unittest.TestCase):
    def make_workspace(self):
        temp = tempfile.TemporaryDirectory(prefix="coo-guide-")
        self.addCleanup(temp.cleanup)
        root = pathlib.Path(temp.name)
        home = root / "home"
        bin_dir = root / "bin"
        remotes = root / "remotes"
        tmp = root / "tmp"
        for path in (home, bin_dir, remotes, tmp):
            path.mkdir()
        env = os.environ.copy()
        for key in list(env):
            if key.startswith("COO_"):
                del env[key]
        gitconfig = root / "gitconfig"
        env.update({
            "HOME": str(home),
            "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", ""),
            "GETTING_STARTED_FAKE_STATE": str(root / "state.json"),
            "GETTING_STARTED_FAKE_REMOTES": str(remotes),
            "GETTING_STARTED_CRONTAB": str(root / "crontab.txt"),
            "GIT_CONFIG_GLOBAL": str(gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp),
        })
        source = root / "coo-source"
        shutil.copytree(
            ROOT,
            source,
            ignore=shutil.ignore_patterns(
                ".git", "__pycache__", ".ruff_cache", ".worktrees", "coo.toml",
                "state", "tmp", ".DS_Store", "*.pyc",
            ),
        )
        for argv in (["git", "init", "-b", "main"], ["git", "add", "-A"],
                     ["git", "-c", "user.name=Guide Test", "-c", "user.email=guide@example.invalid",
                      "commit", "-m", "snapshot"]):
            result = subprocess.run(argv, cwd=source, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for target, fake in (("gh", "fake_gh.py"), ("claude", "fake_claude.py"), ("crontab", "fake_crontab.py")):
            text = (FAKES / fake).read_text(encoding="utf-8")
            body = text.split("\n", 1)[1] if text.startswith("#!") else text
            path = bin_dir / target
            path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
            path.chmod(0o755)
        os.symlink(sys.executable, bin_dir / "python3")
        gitconfig.write_text(
            "[user]\n\tname = Guide Test\n\temail = guide@example.invalid\n"
            "[init]\n\tdefaultBranch = main\n"
            "[protocol \"file\"]\n\tallow = always\n"
            f"[url \"{source.as_uri()}\"]\n\tinsteadOf = https://github.com/karoliang/coo.git\n"
            f"[url \"{remotes.as_uri()}/\"]\n\tinsteadOf = https://github.com/example-owner/\n",
            encoding="utf-8",
        )
        return root, env

    def test_every_guide_command_runs_and_merges_the_first_ticket(self):
        root, env = self.make_workspace()
        guide = GUIDE.read_text(encoding="utf-8")
        blocks = re.findall(r"```bash\n(.*?)```", guide, re.S)
        self.assertGreaterEqual(len(blocks), 10)
        script = "set -euo pipefail\n" + "\n".join(blocks)
        script_path = root / "guide-script.sh"
        script_path.write_text(script, encoding="utf-8")
        result = subprocess.run(
            ["bash", "-euo", "pipefail", str(script_path)],
            cwd=root, env=env, capture_output=True, text=True, timeout=240,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        for expected in (
            "coo-init: wrote coo.toml",
            "coo-labels: applied 13 labels",
            "0 need repair",
            "launch=[1]",
            "#1 [author]: rc=0",
            "coo-check-post: coo-check success",
            "recorded review PASS",
            "allowed-files: ok",
            "ci: green",
            "merged coo-practice#1",
            "MERGED",
        ):
            self.assertIn(expected, result.stdout, output)
        state = json.loads((root / "state.json").read_text(encoding="utf-8"))
        self.assertTrue(state["prs"]["1"]["merged"])
        self.assertEqual(state["prs"]["1"]["state"], "MERGED")
        self.assertEqual(state["issues"]["1"]["state"], "closed")
        self.assertEqual(set(state["prs"]["1"]["files"]), {"greeting.py", "test_greeting.py"})
        crontab = (root / "crontab.txt").read_text(encoding="utf-8")
        self.assertIn("coo-autofill.py", crontab)
        self.assertIn("coo-pipeline.py", crontab)
        self.assertIn("WSL is untested", guide)
        setup = (ROOT / "docs" / "setup.md").read_text(encoding="utf-8")
        self.assertNotIn("```bash", setup)


if __name__ == "__main__":
    unittest.main()
