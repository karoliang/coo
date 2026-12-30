import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "coo-autofill.py"
SPEC = importlib.util.spec_from_file_location("coo_autofill", SCRIPT)
AUTOFILL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUTOFILL)


class AutofillTests(unittest.TestCase):
    def test_empty_issues_prints_run_again_hint(self):
        messages = []

        AUTOFILL.log_empty_ready("product", [], messages.append)

        self.assertEqual(len(messages), 1)
        self.assertIn("just created? run again in 10 seconds", messages[0])

    def test_non_empty_issues_does_not_print_run_again_hint(self):
        messages = []

        AUTOFILL.log_empty_ready("product", [{"number": 1}], messages.append)

        self.assertEqual(messages, [])

    def test_failed_fetch_does_not_print_run_again_hint(self):
        messages = []

        AUTOFILL.log_empty_ready("product", None, messages.append)

        self.assertEqual(messages, [])


if __name__ == "__main__":
    unittest.main()
