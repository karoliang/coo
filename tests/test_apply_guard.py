import os, subprocess, sys, tempfile, unittest
import helpers
G = helpers.load("coo-apply-guard")
TOOL = os.path.join(helpers.TOOLS, "coo-apply-guard.py")
MIG = "BEGIN;\n-- add column\nALTER TABLE t ADD COLUMN c int;\nCREATE FUNCTION f() RETURNS int LANGUAGE plpgsql AS $$\nBEGIN\n  RETURN 1;\nEND;\n$$;\ncommit; -- done\n"
CNT = "-- approved\nSELECT count(*) AS n, 'x' AS k FROM t WHERE c IS NULL;\n"
V = "20261220120000"

class GuardTests(unittest.TestCase):
    def test_strips_tx_and_puts_count_first(self):
        out = G.build(MIG, V, "add_c", CNT, "x|3\n")
        self.assertEqual((out.count("BEGIN;"), out.count("COMMIT;")), (1, 1))
        self.assertNotIn("commit; -- done", out); self.assertIn("RETURN 1;\nEND;", out)   # plpgsql body untouched
        g, m, l = out.index("RAISE EXCEPTION"), out.index("ALTER TABLE"), out.index("INSERT INTO")
        self.assertTrue(out.index("BEGIN;") < g < m < l < out.rindex("COMMIT;"))
        self.assertIn("count(*) AS n", out.split("ALTER TABLE")[0])                      # the approved count SQL itself runs first
        self.assertIn(f"VALUES ('{V}', 'add_c')", out)
    def test_expected_is_sorted_and_blank_lines_ignored(self):
        self.assertEqual(G.norm_expected("b|2\n\na|1\n"), "a|1\nb|2")
    def test_refuses_without_count(self):
        with self.assertRaises(SystemExit) as e: G.build(MIG, V, "n")
        self.assertIn("no count SQL", str(e.exception))
    def test_no_count_needs_a_reason(self):
        with self.assertRaises(SystemExit): G.build(MIG, V, "n", None, None, "  ")
        out = G.build(MIG, V, "n", None, None, "new empty table")
        self.assertIn("NO COUNT GUARD: new empty table", out); self.assertNotIn("RAISE EXCEPTION", out)
    def test_bad_count_sql(self):
        for bad in ("DELETE FROM t", "SELECT 1; SELECT 2", "SELECT $$x$$", ""):
            with self.assertRaises(SystemExit): G.build(MIG, V, "n", bad, "1")
    def test_bad_ids_and_rollback(self):
        for args in (("12ab", "n"), (V, "n;drop")):
            with self.assertRaises(SystemExit): G.build(MIG, args[0], args[1], CNT, "x")
        with self.assertRaises(SystemExit): G.build("ROLLBACK;\n", V, "n", CNT, "x")
    def test_refuses_inline_rollback(self):
        for sql in (
            "ALTER TABLE t ADD COLUMN c int; ROLLBACK;",
            "SELECT 1; rollback transaction;",
            "SELECT 1; ROLLBACK TO SAVEPOINT s;",
            "SELECT 1; ROLLBACK TO s;",
        ):
            with self.assertRaises(SystemExit): G.build(sql, V, "n", CNT, "x")
    def test_refuses_begin_isolation_level(self):
        with self.assertRaises(SystemExit) as e:
            G.build("BEGIN ISOLATION LEVEL SERIALIZABLE;\nALTER TABLE t ADD COLUMN c int;\n", V, "n", CNT, "x")
        self.assertIn("cannot be embedded", str(e.exception))
    def test_ignores_rollback_in_comments_and_quoted_text(self):
        sql = """-- ROLLBACK;\n/* ROLLBACK; /* nested */ */\nALTER TABLE t ADD COLUMN c text DEFAULT 'ROLLBACK;';\nSELECT $$ROLLBACK;$$;\n"""
        out = G.build(sql, V, "n", CNT, "x")
        self.assertIn("ALTER TABLE", out)
    def test_postgres_string_escape_rules(self):
        with self.assertRaises(SystemExit):
            G.build("SELECT 'x\\'; ROLLBACK;", V, "n", CNT, "x")
        out = G.build("SELECT E'x\\'; ROLLBACK;';", V, "n", CNT, "x")
        self.assertIn("SELECT E'x\\'; ROLLBACK;';", out)
    def test_cli_writes_files_and_refuses_without_count(self):
        d = tempfile.mkdtemp()
        def w(n, s):
            with open(f"{d}/{n}", "w") as f: f.write(s)
            return f"{d}/{n}"
        base = [sys.executable, TOOL, "--migration", w("m.sql", MIG), "--version", V, "--name", "add_c"]
        r = subprocess.run(base + ["--count-sql", w("c.sql", CNT), "--expected", w("e.txt", "x|3\n"), "--out", f"{d}/a.sql", "--probe-out", f"{d}/p.sql"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(f"{d}/p.sql") as f: self.assertIn("string_agg", f.read())
        r = subprocess.run(base + ["--out", f"{d}/b.sql"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0); self.assertFalse(os.path.exists(f"{d}/b.sql"))

if __name__ == "__main__":
    unittest.main()
