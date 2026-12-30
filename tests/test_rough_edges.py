import contextlib, io, os, shutil, subprocess, sys, tempfile, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
sys.path.insert(0, os.path.dirname(__file__))
import coo_lib
from helpers import toml_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")

class RoughEdgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg_path = os.path.join(self.tmp.name, "coo.toml")

    def config(self, text=None):
        if text is None:
            from helpers import cfg_for
            text = toml_for(cfg_for(self.tmp.name))
        with open(self.cfg_path, "w") as f: f.write(text)
        return self.cfg_path

    def env(self, path=None):
        return {**os.environ, "COO_CONFIG": self.cfg_path, "PATH": path or os.path.dirname(sys.executable)}

    def test_tier_runs_as_executable(self):
        r = subprocess.run([os.path.join(TOOLS, "tier.py"), "README.md"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_missing_list_command_returns_none_and_clean_skips(self):
        from helpers import cfg_for
        cfg_text = toml_for(cfg_for(self.tmp.name)).replace('list_cmd = "true"', 'list_cmd = "coo-no-such-list-command"')
        self.config(cfg_text)
        cfg = {"lanes": {"list_cmd": "coo-no-such-list-command"}}
        self.assertIsNone(coo_lib.live_workers(cfg))
        r = subprocess.run([sys.executable, os.path.join(TOOLS, "coo-clean.py"), "all"], env=self.env(), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("worker list unavailable: skipping scratch cleanup", r.stdout)
        self.assertNotIn("Traceback", r.stderr + r.stdout)

    def test_sh_returns_readable_errors_for_missing_command_and_timeout(self):
        missing = coo_lib.sh(["coo-no-such-command"])
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("command not found", missing.stderr)
        timed = coo_lib.sh([sys.executable, "-c", "import time; time.sleep(1)"], timeout=0.01)
        self.assertNotEqual(timed.returncode, 0)
        self.assertIn("timed out", timed.stderr)

    def test_missing_gh_fails_closed_in_helpers_and_tools(self):
        from unittest.mock import patch

        err = io.StringIO()
        missing_gh = subprocess.CompletedProcess(
            ["gh", "api", "repos/example/repo"], 127, "", "gh: command not found"
        )
        with patch.object(coo_lib, "sh", return_value=missing_gh) as mock_sh:
            with contextlib.redirect_stderr(err):
                self.assertIsNone(coo_lib.gh_json(["api", "repos/example/repo"]))
        mock_sh.assert_called_once_with(["gh", "api", "repos/example/repo"])
        self.assertIn("gh", err.getvalue())
        from helpers import cfg_for
        self.config(toml_for(cfg_for(self.tmp.name), '[checks]\nrequired_fallback = ["build"]\n'))
        for tool, args in (("coo-ci.py", ["product-a", "1"]), ("coo-allowed-files.py", ["product-a", "1"])):
            r = subprocess.run([sys.executable, os.path.join(TOOLS, tool), *args], env=self.env(), capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0, tool)
            self.assertIn("gh", r.stderr, tool)
            self.assertNotIn("Traceback", r.stderr + r.stdout, tool)

    def check_fixture(self, test_source):
        root = os.path.join(self.tmp.name, "check-fixture")
        tools = os.path.join(root, "tools")
        tests = os.path.join(root, "tests")
        os.makedirs(tools)
        os.makedirs(tests)
        shutil.copyfile(os.path.join(TOOLS, "coo-check.sh"), os.path.join(tools, "coo-check.sh"))
        open(os.path.join(tests, "__init__.py"), "w").close()
        with open(os.path.join(tests, "test_step.py"), "w") as f:
            f.write(test_source)
        bin_dir = os.path.join(self.tmp.name, "bin")
        os.mkdir(bin_dir)
        os.symlink(sys.executable, os.path.join(bin_dir, "python3"))
        env = {**os.environ, "PATH": bin_dir + os.pathsep + os.environ.get("PATH", "")}
        return os.path.join(tools, "coo-check.sh"), env

    def test_coo_check_prints_full_failed_step_output(self):
        script, env = self.check_fixture(
            "import unittest\n"
            "class Failure(unittest.TestCase):\n"
            "    def test_fails_after_buffered_output(self):\n"
            "        print('buffered line\\n' * 30, end='')\n"
            "        self.fail('specific failure marker')\n"
        )
        r = subprocess.run(["/bin/bash", script], env=env, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("run  unit tests", r.stdout)
        self.assertIn("FAIL unit tests", r.stdout)
        self.assertIn("specific failure marker", r.stdout)

    def test_coo_check_reports_step_when_stopped(self):
        marker = os.path.join(self.tmp.name, "started")
        script, env = self.check_fixture(
            "import os, time, unittest\n"
            "class Slow(unittest.TestCase):\n"
            "    def test_slow(self):\n"
            "        open(os.environ['COO_TEST_MARKER'], 'w').close()\n"
            "        time.sleep(30)\n"
        )
        env["COO_TEST_MARKER"] = marker
        proc = subprocess.Popen(
            ["/bin/bash", script], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        deadline = time.monotonic() + 15
        while not os.path.exists(marker) and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(os.path.exists(marker), "slow unit test did not start")
        proc.terminate()
        out, err = proc.communicate(timeout=10)
        self.assertEqual(err, "")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("run  unit tests", out)
        self.assertIn("coo-check: stopped during unit tests", out)

    def test_old_python_version_guard_message(self):
        code = "import runpy,sys; sys.version_info=(3,10); runpy.run_path(sys.argv[1])"
        r = subprocess.run([sys.executable, "-c", code, os.path.join(TOOLS, "coo_config.py")], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stderr.strip(), "coo needs Python 3.11 or newer; found 3.10")
        self.assertNotIn("Traceback", r.stderr)

    def run_coo_check_with_path(self, path):
        return subprocess.run(
            ["/bin/bash", os.path.join(TOOLS, "coo-check.sh")],
            env={**os.environ, "PATH": path}, capture_output=True, text=True,
        )

    def test_coo_check_without_python3_has_one_clear_error(self):
        path = os.path.join(self.tmp.name, "no-python")
        os.mkdir(path)
        os.symlink(shutil.which("dirname"), os.path.join(path, "dirname"))
        r = self.run_coo_check_with_path(path)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.strip(), "coo-check: Python 3.11 or newer is required; python3 not found")
        self.assertEqual(r.stderr, "")
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_coo_check_with_old_python3_has_one_clear_error(self):
        path = os.path.join(self.tmp.name, "old-python")
        os.mkdir(path)
        os.symlink(shutil.which("dirname"), os.path.join(path, "dirname"))
        fake_python = os.path.join(path, "python3")
        with open(fake_python, "w") as f:
            f.write("#!/bin/sh\nif [ \"$2\" = \"import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)\" ]; then exit 1; fi\nprintf '3.9\\n'\n")
        os.chmod(fake_python, 0o755)
        r = self.run_coo_check_with_path(path)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.strip(), "coo-check: Python 3.11 or newer is required; found 3.9")
        self.assertEqual(r.stderr, "")
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_non_127_protection_failure_uses_required_fallback(self):
        import importlib.util
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location("coo_ci", os.path.join(TOOLS, "coo-ci.py"))
        coo_ci = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(coo_ci)
        cfg = {"checks": {"required_fallback": ["build", "lint"]}}
        failed_api = subprocess.CompletedProcess(["gh", "api"], 1, "", "HTTP 404")
        with patch.object(coo_ci.coo_lib, "sh", return_value=failed_api):
            self.assertEqual(coo_ci.required_names(cfg, "example/repo"), ["build", "lint"])

if __name__ == "__main__": unittest.main()
