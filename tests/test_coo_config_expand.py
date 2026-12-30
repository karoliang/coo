import os
import tempfile
import unittest
from unittest.mock import patch

from tools.coo_config import _expand, load


class ConfigExpandTests(unittest.TestCase):
    def test_coo_variables_stay_literal_and_other_variables_expand(self):
        with patch.dict(os.environ, {"COO_PROMPT": "/foreign/prompt", "HOME": "/home/test", "OTHER_VALUE": "expanded"}):
            self.assertEqual(
                _expand("$COO_PROMPT ${COO_LANE} $HOME ${OTHER_VALUE}"),
                "$COO_PROMPT ${COO_LANE} /home/test expanded",
            )

    def test_state_defaults_are_under_expanded_state_dir(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"HOME": tmp}):
            path = os.path.join(tmp, "config.toml")
            with open(path, "w", encoding="utf-8") as f:
                f.write('[site]\nstate_dir = "~/state"\n')
            site = load(path)["site"]
            self.assertEqual(site["mailbox_root"], os.path.join(tmp, "state", "mailbox"))
            self.assertEqual(site["verdicts_file"], os.path.join(tmp, "state", "verdicts.jsonl"))
            self.assertEqual(site["decisions_log"], os.path.join(tmp, "state", "decisions-log.md"))
            self.assertEqual(site["kill_switch"], os.path.join(tmp, "state", "disabled"))

    def test_explicit_state_paths_override_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.toml")
            with open(path, "w", encoding="utf-8") as f:
                f.write('[site]\nstate_dir = "state"\nmailbox_root = "custom/mail"\nverdicts_file = "custom/v.jsonl"\ndecisions_log = "custom/d.md"\nkill_switch = "custom/off"\n')
            site = load(path)["site"]
            self.assertEqual(site["mailbox_root"], "custom/mail")
            self.assertEqual(site["verdicts_file"], "custom/v.jsonl")
            self.assertEqual(site["decisions_log"], "custom/d.md")
            self.assertEqual(site["kill_switch"], "custom/off")


if __name__ == "__main__":
    unittest.main()
