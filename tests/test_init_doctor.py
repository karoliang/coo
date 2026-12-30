import json
import os
import pathlib
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
INIT = TOOLS / "coo-init.py"
DOCTOR = TOOLS / "coo-doctor.py"
FAKES = ROOT / "tests" / "guide_fakes"
sys.path.insert(0, str(TOOLS))
import spec
import tier


class InitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="coo-init-")
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        self.repos = self.root / "repos"
        self.repos.mkdir()
        self.clone = self.repos / "practice"
        self.clone.mkdir()
        self.git(["init", "-b", "main"])
        (self.clone / "app.py").write_text("print('ok')\n", encoding="utf-8")
        self.git(["add", "app.py"])
        self.git(["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "base"])

    def git(self, args, cwd=None):
        result = subprocess.run(["git", *args], cwd=cwd or self.clone, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def init_args(self, output=None, **overrides):
        answers = {
            "org": "example-owner",
            "repos_root": str(self.repos),
            "repos": "practice",
            "test_command": "python3 -m unittest",
            "base_branch": "main",
            "agent_program": "other",
            "max_workers": "3",
        }
        answers.update(overrides)
        args = [sys.executable, str(INIT)]
        for key, value in answers.items():
            if value is not None:
                args.extend(["--" + key.replace("_", "-"), value])
        args.extend(["--output", str(output or (self.root / "coo.toml"))])
        return args

    def run_init(self, *args, **kwargs):
        return subprocess.run(
            args[0], cwd=kwargs.get("cwd", self.root), input=kwargs.get("input"),
            capture_output=True, text=True, timeout=60,
        )

    def test_all_options_write_config_and_never_overwrite(self):
        output = self.root / "coo.toml"
        result = self.run_init(self.init_args(output=output))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("coo-init: wrote", result.stdout)
        self.assertEqual(os.stat(output).st_mode & 0o777, 0o600)
        data = tomllib.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["site"]["org"], "example-owner")
        self.assertEqual(data["site"]["repos_root"], str(self.repos.resolve()))
        self.assertEqual(data["repos"]["names"], ["practice"])
        self.assertEqual(data["repos"]["check_command"], "python3 -m unittest")
        self.assertEqual(data["merge"]["base_branch"], "main")
        self.assertEqual(data["repos"]["caps"]["default"]["author_live"], 3)
        self.assertEqual(data["repos"]["caps"]["default"]["author_per_run"], 3)
        self.assertIn("your-agent-command", data["lanes"]["commands"]["author"])
        self.assertEqual(data["checks"]["required_fallback"], ["coo-check"])
        original = output.read_text(encoding="utf-8")
        again = self.run_init(self.init_args(output=output))
        self.assertEqual(again.returncode, 1)
        self.assertIn("refusing to overwrite", again.stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), original)

    def test_interactive_questions_cover_all_seven_answers(self):
        output = self.root / "interactive.toml"
        answers = "\n".join([
            "example-owner",
            str(self.repos),
            "practice",
            "python3 -m unittest",
            "main",
            "other",
            "2",
        ]) + "\n"
        args = self.init_args(
            output=output, org=None, repos_root=None, repos=None, test_command=None,
            base_branch=None, agent_program=None, max_workers=None,
        )
        result = self.run_init(args, input=answers)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = tomllib.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["site"]["org"], "example-owner")
        self.assertEqual(data["repos"]["names"], ["practice"])
        self.assertEqual(data["repos"]["caps"]["default"]["author_live"], 2)

    def test_interactive_answer_retries_after_a_bad_answer(self):
        output = self.root / "retry.toml"
        answers = "\n".join([
            "bad owner!",
            "example-owner",
            str(self.repos),
            "practice",
            "python3 -m unittest",
            "main",
            "other",
            "2",
        ]) + "\n"
        args = self.init_args(
            output=output, org=None, repos_root=None, repos=None, test_command=None,
            base_branch=None, agent_program=None, max_workers=None,
        )
        result = self.run_init(args, input=answers)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("try again", result.stdout)
        self.assertTrue(output.exists())

    def test_bad_answers_stop_without_writing(self):
        cases = [
            ({"org": "bad owner!"}, "GitHub owner"),
            ({"repos_root": str(self.root / "missing")}, "folder does not exist"),
            ({"repos": "practice,missing"}, "clone missing"),
            ({"test_command": "no-such-command-xyz --flag"}, "command not found"),
            ({"base_branch": "bad branch"}, "not a valid git branch"),
            ({"agent_program": "bogus"}, "choose claude, codex or other"),
            ({"max_workers": "0"}, "whole number"),
            ({"max_workers": "many"}, "whole number"),
        ]
        for overrides, message in cases:
            with self.subTest(overrides=overrides):
                output = self.root / "bad.toml"
                result = self.run_init(self.init_args(output=output, **overrides))
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(message, result.stderr)
                self.assertFalse(output.exists())


class DoctorTests(unittest.TestCase):
    LABELS = [
        "backlog", "needs-triage", "ready-for-author", "lane-claimed", "lane-failed",
        "needs-spec", "spec-proposed", "held", "blocked", "owner", "security", "tier-c",
        "coo-approved",
    ]

    def make_env(self):
        temp = tempfile.TemporaryDirectory(prefix="coo-doctor-")
        self.addCleanup(temp.cleanup)
        root = pathlib.Path(temp.name)
        home = root / "home"
        home.mkdir()
        repos = root / "repos"
        repos.mkdir()
        clone = repos / "practice"
        clone.mkdir()
        bin_dir = root / "bin"
        bin_dir.mkdir()
        crontab_file = root / "crontab.txt"
        state_file = root / "state.json"
        env = os.environ.copy()
        for key in list(env):
            if key.startswith("COO_"):
                del env[key]
        env.update({
            "HOME": str(home),
            "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", ""),
            "GETTING_STARTED_FAKE_STATE": str(state_file),
            "GETTING_STARTED_FAKE_REMOTES": str(root / "remotes"),
            "GETTING_STARTED_CRONTAB": str(crontab_file),
            "GH_TOKEN": "super-secret-token-value",
        })
        for target, fake in (("gh", "fake_gh.py"), ("claude", "fake_claude.py"), ("crontab", "fake_crontab.py")):
            text = (FAKES / fake).read_text(encoding="utf-8")
            body = text.split("\n", 1)[1] if text.startswith("#!") else text
            path = bin_dir / target
            path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
            path.chmod(0o755)
        git_env = dict(env)
        git_env["GIT_CONFIG_GLOBAL"] = str(root / "gitconfig")
        git_env["GIT_CONFIG_NOSYSTEM"] = "1"
        for argv in (
            ["git", "init", "-b", "main"],
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-m", "base"],
            ["git", "config", "user.name", "Test"],
            ["git", "config", "user.email", "test@example.invalid"],
            ["git", "remote", "add", "origin", "https://github.com/example-owner/practice.git"],
        ):
            result = subprocess.run(argv, cwd=clone, env=git_env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        config = root / "coo.toml"
        config.write_text(
            f'[site]\norg = "example-owner"\nrepos_root = "{repos}"\nstate_dir = "{root / "state"}"\n'
            '[repos]\nnames = ["practice"]\ncheck_command = "python3 -m unittest"\n'
            '[lanes.commands]\nauthor = "claude -p \\"$(cat \\"$COO_PROMPT\\")\\""\n'
            'reviewer = "claude -p \\"$(cat \\"$COO_PROMPT\\")\\""\n'
            '[merge]\nbase_branch = "main"\n'
            '[security]\ntrusted_label = "coo-approved"\n'
            '[checks]\nrequired_fallback = ["coo-check"]\n'
            '[tidy]\ndisk_soft_gb = 1\n',
            encoding="utf-8",
        )
        return root, env, state_file, crontab_file, config

    def write_state(self, state_file, *, good):
        state = {
            "owner": "example-owner",
            "repo": "practice",
            "bare_path": "",
            "issues": {},
            "prs": {},
            "labels": list(self.LABELS) if good else [],
            "protection": {"required_status_checks": {"contexts": ["coo-check"]}, "enforce_admins": {"enabled": True}} if good else None,
            "statuses": {},
        }
        state_file.write_text(json.dumps(state), encoding="utf-8")

    def run_doctor(self, env, config):
        return subprocess.run(
            [sys.executable, str(DOCTOR), "--config", str(config)],
            cwd=config.parent, env=env, capture_output=True, text=True, timeout=60,
        )

    def test_doctor_reports_ok_reads_only_and_hides_environment_values(self):
        root, env, state_file, crontab_file, config = self.make_env()
        self.write_state(state_file, good=True)
        crontab_file.write_text(
            "*/10 * * * * cd /tmp/coo && python3 tools/coo-autofill.py --repo practice\n"
            "*/5 * * * * cd /tmp/coo && python3 tools/coo-pipeline.py --repo practice\n",
            encoding="utf-8",
        )
        before_state = state_file.read_text(encoding="utf-8")
        before_files = sorted(str(path) for path in root.rglob("*"))
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 need repair", result.stdout)
        self.assertIn("OK labels example-owner/practice", result.stdout)
        self.assertIn("OK branch protection example-owner/practice", result.stdout)
        self.assertIn("OK lane author", result.stdout)
        self.assertIn("OK timers", result.stdout)
        self.assertEqual(state_file.read_text(encoding="utf-8"), before_state)
        self.assertEqual(sorted(str(path) for path in root.rglob("*")), before_files)
        self.assertNotIn("super-secret-token-value", result.stdout + result.stderr)

    def test_doctor_prints_repair_lines_for_missing_labels_protection_and_timers(self):
        root, env, state_file, crontab_file, config = self.make_env()
        self.write_state(state_file, good=False)
        before_state = state_file.read_text(encoding="utf-8")
        before_files = sorted(str(path) for path in root.rglob("*"))
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL labels example-owner/practice", result.stdout)
        self.assertIn("fix: python3 tools/coo-labels.py --repo practice --apply", result.stdout)
        self.assertIn("FAIL branch protection example-owner/practice", result.stdout)
        self.assertIn("FAIL timers", result.stdout)
        self.assertNotIn("super-secret-token-value", result.stdout + result.stderr)
        self.assertEqual(state_file.read_text(encoding="utf-8"), before_state)
        self.assertEqual(sorted(str(path) for path in root.rglob("*")), before_files)

    def test_doctor_reports_bad_lane_and_fallback_mismatch(self):
        root, env, state_file, crontab_file, config = self.make_env()
        self.write_state(state_file, good=True)
        crontab_file.write_text(
            "*/10 * * * * cd /tmp/coo && python3 tools/coo-autofill.py --repo practice\n"
            "*/5 * * * * cd /tmp/coo && python3 tools/coo-pipeline.py --repo practice\n",
            encoding="utf-8",
        )
        text = config.read_text(encoding="utf-8")
        text = text.replace('author = "claude -p', 'author = "no-such-agent-xyz -p', 1)
        config.write_text(text, encoding="utf-8")
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL lane author", result.stdout)
        self.assertIn("fix:", result.stdout)
        self.assertNotIn("super-secret-token-value", result.stdout + result.stderr)

        state = json.loads(state_file.read_text(encoding="utf-8"))
        state["protection"] = {"required_status_checks": {"contexts": ["build"]}, "enforce_admins": True}
        state_file.write_text(json.dumps(state), encoding="utf-8")
        config.write_text(
            config.read_text(encoding="utf-8").replace("no-such-agent-xyz -p", "claude -p"),
            encoding="utf-8",
        )
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL branch protection example-owner/practice", result.stdout)
        self.assertIn("required_fallback", result.stdout)

    def test_doctor_refuses_disabled_admin_enforcement(self):
        root, env, state_file, crontab_file, config = self.make_env()
        self.write_state(state_file, good=True)
        crontab_file.write_text(
            "*/10 * * * * cd /tmp/coo && python3 tools/coo-autofill.py --repo practice\n"
            "*/5 * * * * cd /tmp/coo && python3 tools/coo-pipeline.py --repo practice\n",
            encoding="utf-8",
        )
        state = json.loads(state_file.read_text(encoding="utf-8"))
        state["protection"]["enforce_admins"] = {"enabled": False}
        state_file.write_text(json.dumps(state), encoding="utf-8")
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL branch protection example-owner/practice", result.stdout)
        self.assertIn("admins", result.stdout)

    def test_doctor_does_not_run_lane_programs(self):
        root, env, state_file, crontab_file, config = self.make_env()
        self.write_state(state_file, good=True)
        crontab_file.write_text(
            "*/10 * * * * cd /tmp/coo && python3 tools/coo-autofill.py --repo practice\n"
            "*/5 * * * * cd /tmp/coo && python3 tools/coo-pipeline.py --repo practice\n",
            encoding="utf-8",
        )
        marker = root / "lane-program-ran"
        probe_bin = root / "probe-bin"
        probe_bin.mkdir()
        probe = probe_bin / "claude"
        probe.write_text(
            f"#!{sys.executable}\n"
            "import pathlib, sys\n"
            f"pathlib.Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n"
            "print('claude version test')\n",
            encoding="utf-8",
        )
        probe.chmod(0o755)
        env["PATH"] = str(probe_bin) + os.pathsep + env["PATH"]
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK lane author: claude found; lane program not run by doctor", result.stdout)
        self.assertFalse(marker.exists())

    def test_doctor_accepts_launchd_timers_without_cron(self):
        root, env, state_file, crontab_file, config = self.make_env()
        self.write_state(state_file, good=True)
        agents = root / "home" / "Library" / "LaunchAgents"
        agents.mkdir(parents=True)
        (agents / "com.example.coo-autofill.plist").write_text(
            "<plist><string>python3 tools/coo-autofill.py --repo practice</string></plist>\n",
            encoding="utf-8",
        )
        (agents / "com.example.coo-pipeline.plist").write_text(
            "<plist><string>python3 tools/coo-pipeline.py --repo practice</string></plist>\n",
            encoding="utf-8",
        )
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK timers: autofill and pipeline are scheduled (launchd)", result.stdout)

    def test_doctor_accepts_systemd_timers_without_cron(self):
        root, env, state_file, crontab_file, config = self.make_env()
        self.write_state(state_file, good=True)
        units = root / "home" / ".config" / "systemd" / "user"
        units.mkdir(parents=True)
        (units / "coo-autofill.service").write_text(
            "ExecStart=/bin/bash -lc 'python3 tools/coo-autofill.py --repo practice'\n",
            encoding="utf-8",
        )
        (units / "coo-autofill.timer").write_text(
            "Unit=coo-autofill.service\n", encoding="utf-8",
        )
        (units / "coo-pipeline.service").write_text(
            "ExecStart=/bin/bash -lc 'python3 tools/coo-pipeline.py --repo practice'\n",
            encoding="utf-8",
        )
        (units / "coo-pipeline.timer").write_text(
            "Unit=coo-pipeline.service\n", encoding="utf-8",
        )
        wants = units / "timers.target.wants"
        wants.mkdir()
        (wants / "coo-autofill.timer").symlink_to("../coo-autofill.timer")
        (wants / "coo-pipeline.timer").symlink_to("../coo-pipeline.timer")
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK timers: autofill and pipeline are scheduled (systemd)", result.stdout)

    def test_doctor_refuses_inactive_or_misconfigured_systemd_timers(self):
        root, env, state_file, crontab_file, config = self.make_env()
        self.write_state(state_file, good=True)
        units = root / "home" / ".config" / "systemd" / "user"
        units.mkdir(parents=True)
        (units / "coo-autofill.service").write_text(
            "ExecStart=/bin/bash -lc 'python3 tools/coo-autofill.py --repo practice'\n",
            encoding="utf-8",
        )
        (units / "coo-autofill.timer").write_text(
            "Unit=coo-autofill.service\n", encoding="utf-8",
        )
        (units / "coo-pipeline.service").write_text(
            "ExecStart=/bin/bash -lc 'python3 tools/coo-pipeline.py --repo practice'\n",
            encoding="utf-8",
        )
        (units / "coo-pipeline.timer").write_text(
            "Unit=wrong.service\n", encoding="utf-8",
        )
        wants = units / "timers.target.wants"
        wants.mkdir()
        (wants / "coo-pipeline.timer").symlink_to("../coo-pipeline.timer")
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL timers: missing timer for coo-autofill.py, coo-pipeline.py", result.stdout)

        # Enabling autofill and fixing the pipeline target makes the timers pass.
        (wants / "coo-autofill.timer").symlink_to("../coo-autofill.timer")
        (units / "coo-pipeline.timer").write_text(
            "Unit=coo-pipeline.service\n", encoding="utf-8",
        )
        result = self.run_doctor(env, config)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK timers", result.stdout)

    def test_doctor_missing_config_writes_nothing(self):
        temp = tempfile.TemporaryDirectory(prefix="coo-doctor-empty-")
        self.addCleanup(temp.cleanup)
        root = pathlib.Path(temp.name)
        bin_temp = tempfile.TemporaryDirectory(prefix="coo-doctor-bin-")
        self.addCleanup(bin_temp.cleanup)
        bin_dir = pathlib.Path(bin_temp.name)
        text = (FAKES / "fake_gh.py").read_text(encoding="utf-8")
        body = text.split("\n", 1)[1] if text.startswith("#!") else text
        fake = bin_dir / "gh"
        fake.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
        fake.chmod(0o755)
        env = os.environ.copy()
        env["HOME"] = str(root)
        env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
        env.pop("COO_CONFIG", None)
        env["GH_TOKEN"] = "another-secret-token"
        env["GETTING_STARTED_FAKE_STATE"] = str(bin_dir / "state.json")
        result = subprocess.run(
            [sys.executable, str(DOCTOR)],
            cwd=root, env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL config:", result.stdout)
        self.assertIn("fix:", result.stdout)
        self.assertNotIn("another-secret-token", result.stdout + result.stderr)
        self.assertEqual(list(root.iterdir()), [])


class PracticeTests(unittest.TestCase):
    def test_practice_project_tests_pass_and_tickets_match_the_three_cases(self):
        practice = ROOT / "examples" / "practice"
        result = subprocess.run(
            [sys.executable, "-m", "unittest"],
            cwd=practice, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        tickets = practice / "tickets"
        first, first_error = spec.parse_spec((tickets / "01-add-test-instructions.md").read_text(encoding="utf-8"))
        second, second_error = spec.parse_spec((tickets / "02-add-farewell.md").read_text(encoding="utf-8"))
        third, third_error = spec.parse_spec((tickets / "03-must-be-refused.md").read_text(encoding="utf-8"))
        self.assertIsNone(first_error)
        self.assertIsNone(second_error)
        self.assertIsNone(third_error)
        self.assertEqual(tier.classify(first["files"])[0], "A")
        self.assertEqual(tier.classify(second["files"])[0], "B")
        self.assertEqual(third["files"], ["greeting.py"])
        self.assertFalse(spec.allowed("README.md", third["files"]))
        self.assertIn("README.md", (tickets / "03-must-be-refused.md").read_text(encoding="utf-8"))
        before = subprocess.run(
            ["bash", "-c", first["check"]], cwd=practice, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(before.returncode, 0)
        before_second = subprocess.run(
            ["bash", "-c", second["check"]], cwd=practice, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(before_second.returncode, 0)


if __name__ == "__main__":
    unittest.main()
