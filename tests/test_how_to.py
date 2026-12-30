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
HOWTO = ROOT / "docs" / "how-to"
FAKES = ROOT / "tests" / "guide_fakes"

PAGE_ORDER = [
    "connect-an-agent.md",
    "other-agent.md",
    "write-a-ticket.md",
    "add-a-repository.md",
    "update-coo.md",
    "fix-failed-review-or-check.md",
    "limits-and-costs.md",
    "run-by-itself.md",
    "stop-and-pause.md",
    "choose-tiers.md",
    "seats-and-skills.md",
    "remove-coo.md",
]


class HowToTests(unittest.TestCase):
    def make_workspace(self):
        temp = tempfile.TemporaryDirectory(prefix="coo-howto-")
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
        fakes = (
            ("gh", "fake_gh.py"), ("claude", "fake_claude.py"), ("codex", "fake_codex.py"),
            ("your-agent", "fake_your_agent.py"), ("crontab", "fake_crontab.py"),
            ("launchctl", "fake_launchctl.py"), ("systemctl", "fake_systemctl.py"),
        )
        for target, fake in fakes:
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
        return root, env, remotes

    def run_script(self, blocks, env, cwd):
        script = "set -euo pipefail\n" + "\n".join(blocks)
        path = pathlib.Path(env["TMPDIR"]) / "howto-script.sh"
        path.write_text(script, encoding="utf-8")
        return subprocess.run(
            ["bash", "-euo", "pipefail", str(path)],
            cwd=cwd, env=env, capture_output=True, text=True, timeout=180,
        )

    def test_every_how_to_command_runs_and_remove_cleans_up(self):
        root, env, remotes = self.make_workspace()
        guide = GUIDE.read_text(encoding="utf-8")
        guide_blocks = re.findall(r"```bash\n(.*?)```", guide, re.S)
        result = self.run_script(guide_blocks, env, root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        home = root / "home"
        clone = home / "coo-work" / "coo"
        env["COO_CONFIG"] = str(clone / "coo.toml")
        crontab = root / "crontab.txt"

        bare = remotes / "second-repo.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)], env=env, check=True,
                       capture_output=True, text=True)
        seed = root / "second-seed"
        seed.mkdir()
        (seed / "README.md").write_text("second\n", encoding="utf-8")
        for argv in (
            ["git", "init", "-b", "main"], ["git", "add", "."],
            ["git", "-c", "user.name=Seed", "-c", "user.email=seed@example.invalid", "commit", "-m", "seed"],
            ["git", "push", str(bare), "main:main"],
        ):
            subprocess.run(argv, cwd=seed, env=env, check=True, capture_output=True, text=True)

        pages = sorted(p.name for p in HOWTO.glob("*.md"))
        self.assertEqual(pages, sorted(PAGE_ORDER))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for page in pages:
            self.assertIn(f"docs/how-to/{page}", readme)

        connect = (HOWTO / "connect-an-agent.md").read_text(encoding="utf-8")
        self.assertIn("Claude Code `2.1.352`", connect)
        self.assertIn("codex-cli 0.180.0", connect)
        self.assertIn("2026-12-30", connect)
        tickets = (HOWTO / "write-a-ticket.md").read_text(encoding="utf-8")
        self.assertIn("## Five good tickets", tickets)
        self.assertIn("## Five bad tickets", tickets)

        for page in PAGE_ORDER:
            if page == "stop-and-pause.md":
                with crontab.open("a", encoding="utf-8") as stream:
                    stream.write("0 3 * * * /usr/bin/true\n")
            text = (HOWTO / page).read_text(encoding="utf-8")
            blocks = re.findall(r"```bash\n(.*?)```", text, re.S)
            if page in ("write-a-ticket.md", "seats-and-skills.md"):
                self.assertEqual(blocks, [])
                continue
            self.assertTrue(blocks, f"{page} has no bash block")
            cwd = root if page == "remove-coo.md" else clone
            result = self.run_script(blocks, env, cwd)
            self.assertEqual(result.returncode, 0, page + "\n" + result.stdout + result.stderr)
            if page == "add-a-repository.md":
                self.assertTrue((home / "coo-work" / "repos" / "second-repo" / ".git").is_dir())
                second_name = subprocess.run(
                    ["git", "-C", str(home / "coo-work" / "repos" / "second-repo"),
                     "config", "--get", "user.name"], capture_output=True, text=True, env=env,
                )
                self.assertEqual(second_name.stdout.strip(), "Your Name")
            if page == "stop-and-pause.md":
                self.assertFalse((home / ".coo" / "state" / "disabled").exists())
                lines = crontab.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines, ["0 3 * * * /usr/bin/true"])
            if page == "remove-coo.md":
                self.assertFalse((home / ".coo").exists())
                self.assertFalse((home / "coo-work" / "coo").exists())
                self.assertFalse((home / "coo-work" / "repos" / "coo-practice").exists())
                self.assertTrue((home / "coo-work" / "repos" / "second-repo").exists())
                self.assertEqual(crontab.read_text(encoding="utf-8").splitlines(),
                                 ["0 3 * * * /usr/bin/true"])


if __name__ == "__main__":
    unittest.main()
