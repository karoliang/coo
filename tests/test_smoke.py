import importlib.util
import json
import os
import pathlib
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


if __name__ == "__main__":
    unittest.main()
