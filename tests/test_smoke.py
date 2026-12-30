import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
FAKE_GH = ROOT / "tests" / "smoke" / "fake_gh.py"


class FakeGhTests(unittest.TestCase):
    def test_failure_modes_are_offline_and_do_not_mutate(self):
        with tempfile.TemporaryDirectory() as directory:
            state = pathlib.Path(directory) / "state.json"
            state.write_text(json.dumps({"issues": [], "prs": {}, "mutations": []}))
            for mode in ("404", "502", "empty", "rotate"):
                env = os.environ.copy()
                env["COO_FAKE_GH_STATE"] = str(state)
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


if __name__ == "__main__":
    unittest.main()
