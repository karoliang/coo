"""Guard the public CI triggers and matrix."""

from pathlib import Path
import re
import unittest


WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "ci.yml"


class CIWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_push_and_pull_request_triggers_enabled(self):
        trigger = re.search(
            r"(?ms)^on:\n(?P<body>.*?)(?=^[^ \t#][^\n]*:|\Z)", self.workflow
        )
        self.assertIsNotNone(trigger)
        keys = set()
        for line in trigger.group("body").splitlines():
            match = re.match(r"^  ([A-Za-z_][A-Za-z0-9_-]*):", line)
            if match:
                keys.add(match.group(1))
        self.assertTrue({"push", "pull_request"} <= keys, keys)
        self.assertNotIn("workflow_dispatch", keys)

    def test_public_matrix(self):
        lines = self.workflow.splitlines()
        matrix_start = lines.index("      matrix:")
        entries = []
        for line in lines[matrix_start + 1 :]:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if len(line) - len(line.lstrip()) <= 6:
                break
            entries.append(stripped)
        self.assertIn("os: [ubuntu-latest, macos-latest]", entries)
        self.assertIn('python: ["3.11", "3.12", "3.13", "3.x"]', entries)


if __name__ == "__main__":
    unittest.main()
