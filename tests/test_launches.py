import os, re, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datetime import datetime, timedelta
import helpers  # noqa: F401  (puts tools/ on sys.path)
import coo_launches as L

def ago(h): return (datetime.now().astimezone() - timedelta(hours=h)).isoformat(timespec="seconds")

class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.p = os.path.join(tempfile.mkdtemp(), "launches.jsonl")
    def test_append_bare_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = os.getcwd()
            try:
                os.chdir(tmp)
                L.append("launches.jsonl", {"ev": "launch", "id": "bare"})
                self.assertEqual(L.read("launches.jsonl"), [{"ev": "launch", "id": "bare"}])
            finally:
                os.chdir(cwd)
    def put(self, row, hours):
        row["ts"] = ago(hours); L.append(self.p, row)
    def test_launch_and_outcome_lines(self):
        lid = L.launch(self.p, "product-a", "author", "t1", worktree="/w")
        L.outcome(self.p, lid, "pr_opened", pr=7)
        a, b = L.read(self.p)
        self.assertEqual((a["ev"], a["repo"], a["lane"], a["worktree"]), ("launch", "product-a", "author", "/w"))
        self.assertEqual((b["ev"], b["outcome"], b["pr"], b["repo"], b["lane"]), ("outcome", "pr_opened", 7, "product-a", "author"))
        self.assertEqual(oct(os.stat(self.p).st_mode & 0o777), "0o600")
    def test_launch_ids_are_unique_and_both_counted(self):
        first = L.launch(self.p, "product-a", "author", "t1")
        second = L.launch(self.p, "product-a", "author", "t1")
        self.assertNotEqual(first, second)
        stats = L.build(self.p, L.dur("24h"), L.dur("8h"))[("product-a", "author")]
        self.assertEqual(stats["launches"], 2)
    def test_launch_rejects_caller_id(self):
        with self.assertRaises(TypeError):
            L.launch(self.p, "product-a", "author", "t1", lid="same")
    def test_launch_cli_and_outcome_id(self):
        tmp = tempfile.mkdtemp()
        state_dir = os.path.join(tmp, "state")
        kill_switch = os.path.join(tmp, "STOP")
        config = os.path.join(tmp, "coo.toml")
        with open(config, "w") as f:
            f.write(f'[site]\nstate_dir = "{state_dir}"\nkill_switch = "{kill_switch}"\n')
        env = {**os.environ, "COO_CONFIG": config}
        cli = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "coo_launches.py")

        launched = subprocess.run(
            [sys.executable, cli, "launch", "--repo", "product-a", "--lane", "author", "--tag", "t1"],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(launched.returncode, 0, launched.stderr)
        lid = launched.stdout.strip()
        self.assertRegex(lid, re.compile(r"^[0-9a-f]{32}$"))
        ledger = os.path.join(state_dir, "launches.jsonl")
        launches = L.read(ledger)
        self.assertTrue(any(row.get("ev") == "launch" and row.get("id") == lid for row in launches))

        rejected = subprocess.run(
            [sys.executable, cli, "launch", "--id", "x", "--repo", "product-a", "--lane", "author", "--tag", "t1"],
            capture_output=True, text=True, env=env,
        )
        self.assertNotEqual(rejected.returncode, 0)

        outcome = subprocess.run(
            [sys.executable, cli, "outcome", "--id", lid, "--outcome", "failed"],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(outcome.returncode, 0, outcome.stderr)
    def test_bad_outcome_refused(self):
        with self.assertRaises(ValueError): L.outcome(self.p, "x", "merged")
    def test_record_starts_launch_when_none_waiting(self):
        lid = L.record(self.p, "pr_opened", repo="product-a", lane="author", tag="issue1", pr=4)
        rows = L.read(self.p)
        self.assertEqual([r["ev"] for r in rows], ["launch", "outcome"])
        self.assertEqual(rows[0]["id"], lid); self.assertEqual(rows[1]["id"], lid)
        self.assertEqual((rows[1]["outcome"], rows[1]["pr"], rows[1]["tag"]), ("pr_opened", 4, "issue1"))
        stats = L.build(self.p, L.dur("24h"), L.dur("8h"))[("product-a", "author")]
        self.assertEqual((stats["launches"], stats["ok"], stats["outcomes"]["pr_opened"]), (1, 1, 1))
    def test_record_links_to_waiting_launch(self):
        lid = L.launch(self.p, "product-a", "author", "issue2")
        self.assertEqual(L.record(self.p, "failed", "no changed files", repo="product-a", lane="author", tag="issue2"), lid)
        rows = L.read(self.p)
        self.assertEqual([r["ev"] for r in rows], ["launch", "outcome"])
        self.assertEqual(rows[1]["id"], lid)
        self.assertEqual(rows[1]["reason"], "no changed files")
    def test_record_after_finished_launch_starts_a_new_one(self):
        first = L.record(self.p, "no_change", repo="product-a", lane="author", tag="issue3")
        second = L.record(self.p, "no_change", repo="product-a", lane="author", tag="issue3")
        self.assertNotEqual(first, second)
        self.assertEqual([r["ev"] for r in L.read(self.p)], ["launch", "outcome", "launch", "outcome"])
    def test_report_counts_share_reasons_and_sweep(self):
        for i, (o, why) in enumerate([("pr_opened", ""), ("failed", "stale branch"), ("failed", "stale branch"), ("no_change", "clean tree")]):
            self.put({"ev": "launch", "id": f"a{i}", "repo": "product-a", "lane": "author", "tag": "t"}, 2)
            self.put({"ev": "outcome", "id": f"a{i}", "repo": "product-a", "lane": "author", "tag": "t", "outcome": o, "reason": why}, 1)
        self.put({"ev": "launch", "id": "old", "repo": "product-a", "lane": "author", "tag": "t"}, 12)      # swept to killed
        self.put({"ev": "launch", "id": "run", "repo": "product-a", "lane": "author", "tag": "t"}, 0.1)     # still running
        self.put({"ev": "launch", "id": "gone", "repo": "product-a", "lane": "author", "tag": "t"}, 90)     # outside window
        self.put({"ev": "outcome", "id": None, "repo": "product-a", "lane": "author", "tag": "z", "outcome": "refused_by_governor", "reason": "load"}, 1)
        s = L.build(self.p, L.dur("24h"), L.dur("8h"))[("product-a", "author")]
        self.assertEqual((s["launches"], s["ok"], s["refused"]), (6, 1, 1))
        self.assertEqual(s["outcomes"]["killed"], 1); self.assertEqual(s["outcomes"]["running"], 1)
        self.assertEqual(s["reasons"].most_common(1)[0], ("failed: stale branch", 2))
        txt = L.render(L.build(self.p, L.dur("24h"), L.dur("8h")), "24h"); self.assertIn("TOTAL launches 6", txt)
    def test_empty_and_duration(self):
        self.assertIn("no launches", L.render(L.build(self.p, 3600, 3600), "1h"))
        with self.assertRaises(ValueError): L.dur("soon")

if __name__ == "__main__":
    unittest.main()
