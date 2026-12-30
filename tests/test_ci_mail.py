import os, tempfile, unittest
from helpers import load, cfg_for
import coo_lib

class CiTests(unittest.TestCase):
    def test_failing(self):
        f = load("coo-ci").failing
        self.assertEqual(f([{"name": "build", "conclusion": "SUCCESS"}], ""), [])
        self.assertEqual(f([{"name": "build", "conclusion": "FAILURE"}], ""), ["build"])
        self.assertEqual(f([{"name": "build", "state": "PENDING"}], ""), ["build"])
        self.assertEqual(f([{"name": "lint [advisory]", "conclusion": "FAILURE"}, {"name": "t", "conclusion": "SUCCESS"}], "[advisory]"), [])
    def test_no_checks_is_not_green(self):
        f = load("coo-ci").failing
        self.assertTrue(f([], "")); self.assertTrue(f(None, "")); self.assertTrue(f([{"name": "x [advisory]", "conclusion": "SUCCESS"}], "[advisory]"))
    def test_only_required_names_count(self):
        f = load("coo-ci").failing; roll = [{"name": "build", "conclusion": "SUCCESS"}, {"name": "evil-extra", "conclusion": "FAILURE"}]
        self.assertEqual(f(roll, "", ["build"]), [])                                  # a PR-added failing check is not required
        self.assertEqual(f([{"name": "evil-extra", "conclusion": "SUCCESS"}], "", ["build"]), ["build (missing)"])  # a lookalike cannot stand in
        self.assertEqual(f([{"name": "build (ubuntu, 3.11)", "conclusion": "SUCCESS"}], "", ["build"]), [])
        self.assertEqual(f([{"name": "build-fake", "conclusion": "SUCCESS"}], "", ["build"]), ["build (missing)"])
        self.assertEqual(f([{"name": "build", "state": "PENDING"}], "", ["build"]), ["build"])
    def test_suffix_is_data_not_code(self):
        self.assertEqual(load("coo-ci").failing([{"name": 'a")|x', "conclusion": "SUCCESS"}], '")|x'), ["no checks reported"])

class MailTests(unittest.TestCase):
    def test_seat_names(self):
        for ok in ("cto", "product-a", "my_repo", "a.b"): self.assertTrue(coo_lib.seat_ok(ok), ok)
        for bad in ("", "../x", "a/b", ".hidden", "..", "a..b", "x\0y", "-x", None): self.assertFalse(coo_lib.seat_ok(bad), repr(bad))
    def test_note_rejects_traversal_and_writes_inside(self):
        tmp = tempfile.mkdtemp(); cfg = cfg_for(tmp)
        with self.assertRaises(ValueError): coo_lib.note(cfg, "../evil", "n.md", "x")
        with self.assertRaises(ValueError): coo_lib.note(cfg, "cto", "../n.md", "x")
        coo_lib.note(cfg, "cto", "n.md", "hello"); self.assertTrue(os.path.exists(os.path.join(tmp, "mail", "cto", "inbox", "n.md")))
    def test_note_skipped_under_kill_switch(self):
        tmp = tempfile.mkdtemp(); cfg = cfg_for(tmp); open(cfg["site"]["kill_switch"], "w").close()
        coo_lib.note(cfg, "cto", "n.md", "x"); self.assertFalse(os.path.exists(os.path.join(tmp, "mail")))

if __name__ == "__main__": unittest.main()

class VersionTests(unittest.TestCase):
    def test_version_command(self):
        import subprocess, sys
        from helpers import TOOLS
        out = subprocess.run([sys.executable, os.path.join(TOOLS, "coo_config.py"), "--version"], capture_output=True, text=True).stdout.strip()
        self.assertRegex(out, r"^\d+\.\d+\.\d+$")
