import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
FAKE_GH = ROOT / "tests" / "smoke" / "fake_gh.py"
SMOKE = ROOT / "tests" / "smoke" / "smoke.py"


def load_smoke_harness():
    spec = importlib.util.spec_from_file_location("coo_smoke_harness", SMOKE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeGhTests(unittest.TestCase):
    def test_failure_modes_are_offline_and_do_not_mutate(self):
        with tempfile.TemporaryDirectory() as directory:
            state = pathlib.Path(directory) / "state.json"
            state.write_text(json.dumps({"issues": [], "prs": {}, "mutations": []}))
            for mode in ("404", "502", "empty", "rotate"):
                env = os.environ.copy()
                env["FAKE_GH_STATE"] = str(state)
                env["COO_FAKE_GH_FAILURE"] = mode
                result = subprocess.run(
                    [sys.executable, str(FAKE_GH), "api", "repos/example/repo/issues"],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(json.loads(state.read_text())["mutations"], [])


class WorkerEnvironmentTests(unittest.TestCase):
    def test_fake_gh_state_survives_lane_environment_scrub(self):
        smoke = load_smoke_harness()
        harness = smoke.Smoke()
        try:
            harness.write_state([harness.issue(9)])
            harness.call(sys.executable, smoke.TOOLS / "coo-autofill.py", "--repo", "product")
            harness.wait("issue9")
            state = harness.state()
            self.assertIn("lane-claimed", [label["name"] for label in state["issues_by_number"]["9"]["labels"]])
            prs = list(state["prs"].values())
            self.assertEqual(len(prs), 1)
            self.assertTrue(prs[0]["headRefOid"])
            self.assertEqual(prs[0]["body"], "Closes #9")
        finally:
            harness.close()


class GateSmokeStepTests(unittest.TestCase):
    def build_gate(self, directory, smoke_source):
        root = pathlib.Path(directory) / "gate"
        tools = root / "tools"
        tests = root / "tests"
        (tests / "smoke").mkdir(parents=True)
        tools.mkdir()
        shutil.copyfile(ROOT / "tools" / "coo-check.sh", tools / "coo-check.sh")
        shutil.copyfile(ROOT / "coo.example.toml", root / "coo.example.toml")
        (tests / "__init__.py").write_text("")
        (tests / "test_ok.py").write_text("import unittest\n\nclass Ok(unittest.TestCase):\n    def test_ok(self):\n        pass\n")
        (tests / "smoke" / "smoke.py").write_text(smoke_source)
        for name in ("coo-lint-repo.py", "coo-autofill.py", "coo-pipeline.py", "coo-reap.py", "coo-clean.py"):
            (tools / name).write_text("pass\n")
        for name in ("coo-ship.sh", "coo-tidy.sh"):
            (tools / name).write_text("exit 0\n")
        bin_dir = pathlib.Path(directory) / "bin"
        bin_dir.mkdir()
        for name in ("python3", "bash", "sed", "mktemp", "cat", "rm", "dirname"):
            target = sys.executable if name == "python3" else shutil.which(name)
            self.assertIsNotNone(target, name)
            os.symlink(target, bin_dir / name)
        return tools / "coo-check.sh", {"PATH": str(bin_dir)}

    def run_gate(self, smoke_source):
        with tempfile.TemporaryDirectory() as directory:
            script, env = self.build_gate(directory, smoke_source)
            return subprocess.run(
                ["/bin/bash", str(script)], env=env, capture_output=True, text=True, timeout=120, check=False
            )

    def test_gate_runs_smoke_step_and_prints_full_failure_output(self):
        passing = self.run_gate("print('PASS smoke check one')\nprint('PASS smoke check two')\n")
        self.assertEqual(passing.returncode, 0, passing.stdout + passing.stderr)
        self.assertIn("ok   smoke", passing.stdout)
        self.assertIn("coo-check: all good", passing.stdout)
        failing = self.run_gate(
            "import sys\nprint('PASS smoke check one')\nprint('FAIL smoke check two: gate marker')\nsys.exit(1)\n"
        )
        self.assertNotEqual(failing.returncode, 0)
        self.assertIn("FAIL smoke", failing.stdout)
        self.assertIn("PASS smoke check one", failing.stdout)
        self.assertIn("FAIL smoke check two: gate marker", failing.stdout)
        self.assertIn("coo-check: FAILED", failing.stdout)


if __name__ == "__main__":
    unittest.main()
