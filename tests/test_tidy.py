import json, os, subprocess, sys, tempfile, time, unittest
from helpers import load, cfg_for, toml_for, TOOLS

def g(path, *a):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-C", path, *a], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()

class ReapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.cfg = cfg_for(self.tmp)
        origin = os.path.join(self.tmp, "origin.git"); self.repo = os.path.join(self.tmp, "src", "product-a"); os.makedirs(os.path.dirname(self.repo))
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True)
        subprocess.run(["git", "clone", "-q", origin, self.repo], check=True, capture_output=True)
        open(os.path.join(self.repo, "a.txt"), "w").write("a\n"); g(self.repo, "add", "a.txt"); g(self.repo, "commit", "-qm", "init")
        g(self.repo, "push", "-q", "origin", "HEAD:main"); g(self.repo, "fetch", "-q", "origin"); g(self.repo, "remote", "set-head", "origin", "main")
        self.cfgfile = os.path.join(self.tmp, "coo.toml")
        open(self.cfgfile, "w").write(toml_for(self.cfg, "[tidy]\nworktree_min_idle_hours = 0\nmax_worktrees_per_run = 20\n"))
        self.wt = {}
        for b in ("merged", "dirty", "unmerged", "live-one", "openpr", "squashed"): self.add(b)
        open(os.path.join(self.wt["dirty"], "new.txt"), "w").write("x")
        self.commit("unmerged"); self.commit("squashed")
    def add(self, b):
        p = os.path.join(self.repo, ".worktrees", b); g(self.repo, "worktree", "add", "-q", "-b", b, p, "origin/main"); self.wt[b] = p
    def commit(self, b):
        open(os.path.join(self.wt[b], b + ".txt"), "w").write(b); g(self.wt[b], "add", "."); g(self.wt[b], "commit", "-qm", b)
    def run_reap(self, *args, ctx=None):
        cf = os.path.join(self.tmp, "ctx.json")
        ctx = ctx or {"live": ["author product-a live-one"], "open_heads": ["openpr"], "merged": {"squashed": g(self.wt["squashed"], "rev-parse", "HEAD")}}
        json.dump(ctx, open(cf, "w"))
        return subprocess.run([sys.executable, os.path.join(TOOLS, "coo-reap.py"), "--ctx", cf, *args], capture_output=True, text=True,
                              env={**os.environ, "COO_CONFIG": self.cfgfile})
    def exists(self, b): return os.path.isdir(self.wt[b])

    def test_dry_run_changes_nothing(self):
        r = self.run_reap(); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("remove product-a:merged", r.stdout)
        self.assertTrue(all(self.exists(b) for b in self.wt))
    def test_apply_removes_only_landed_clean_dead_worktrees(self):
        r = self.run_reap("--apply"); self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertFalse(self.exists("merged")); self.assertFalse(self.exists("squashed"))
        for keep in ("dirty", "unmerged", "live-one", "openpr"): self.assertTrue(self.exists(keep), keep)
    def test_unique_commits_archived_before_removal(self):
        head = g(self.wt["squashed"], "rev-parse", "HEAD"); self.run_reap("--apply")
        refs = g(self.repo, "for-each-ref", "--format=%(objectname) %(refname)", "refs/archive/")
        self.assertIn(head, refs); self.assertIn("squashed", refs)
    def test_unknown_state_means_skip(self):
        self.run_reap("--apply", ctx={"live": None, "open_heads": [], "merged": {}}); self.assertTrue(all(self.exists(b) for b in self.wt))
        self.run_reap("--apply", ctx={"live": [], "open_heads": None, "merged": {}}); self.assertTrue(all(self.exists(b) for b in self.wt))
    def test_cap(self):
        self.run_reap("--apply", "--max", "1"); self.assertEqual(sum(not self.exists(b) for b in ("merged", "squashed")), 1)
    def test_kill_switch_blocks_apply(self):
        open(self.cfg["site"]["kill_switch"], "w").close(); r = self.run_reap("--apply")
        self.assertNotEqual(r.returncode, 0); self.assertTrue(self.exists("merged"))
    def test_never_touches_main_worktree_or_outside_dir(self):
        outside = os.path.join(self.tmp, "elsewhere"); g(self.repo, "worktree", "add", "-q", "-b", "outside", outside, "origin/main")
        self.run_reap("--apply"); self.assertTrue(os.path.isdir(outside)); self.assertTrue(os.path.isdir(self.repo))

class ReapFailClosedTests(unittest.TestCase):
    def test_archive_ref_fails_closed_on_git_error_or_non_numeric(self):
        m = load("coo-reap"); logs = []
        real = m.git
        class R:  # a fake CompletedProcess
            def __init__(s, rc, out): s.returncode, s.stdout, s.stderr = rc, out, ""
        for rc, out in ((128, ""), (0, ""), (0, "abc"), (1, "0")):
            m.git = lambda path, *a, rc=rc, out=out: R(0, "deadbeef") if a[:1] == ("rev-parse",) else R(rc, out)
            self.assertFalse(m.archive_ref("/r", "/r/w", "b", logs.append), (rc, out))
        m.git = lambda path, *a: R(0, "deadbeef") if a[:1] == ("rev-parse",) else R(0, "0")
        self.assertTrue(m.archive_ref("/r", "/r/w", "b", logs.append)); m.git = real

class TidyShTests(unittest.TestCase):
    def test_cap_and_checked_out_branches(self):
        tmp = tempfile.mkdtemp(); cfg = cfg_for(tmp); origin = os.path.join(tmp, "o.git"); repo = os.path.join(tmp, "src", "product-a"); os.makedirs(os.path.dirname(repo))
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True); subprocess.run(["git", "clone", "-q", origin, repo], check=True, capture_output=True)
        open(os.path.join(repo, "a"), "w").write("a"); g(repo, "add", "a"); g(repo, "commit", "-qm", "i"); g(repo, "push", "-q", "origin", "HEAD:main"); g(repo, "fetch", "-q", "origin"); g(repo, "remote", "set-head", "origin", "main")
        for b in ("m1", "m2", "m3", "inwt"): g(repo, "branch", b, "origin/main")
        g(repo, "worktree", "add", "-q", os.path.join(tmp, "wt"), "inwt")
        cf = os.path.join(tmp, "coo.toml"); open(cf, "w").write(toml_for(cfg, "[tidy]\nmax_branches_per_run = 2\n"))
        env = {**os.environ, "COO_CONFIG": cf}; sh = os.path.join(TOOLS, "coo-tidy.sh")
        out = subprocess.run(["bash", sh], capture_output=True, text=True, env=env).stdout; self.assertEqual(out.count("would delete"), 2); self.assertNotIn("inwt", out)
        subprocess.run(["bash", sh, "--apply"], capture_output=True, text=True, env=env)
        left = g(repo, "branch", "--format=%(refname:short)").split(); self.assertIn("inwt", left); self.assertEqual(len([b for b in left if b in ("m1", "m2", "m3")]), 1)
        open(cfg["site"]["kill_switch"], "w").close(); r = subprocess.run(["bash", sh, "--apply"], capture_output=True, text=True, env=env); self.assertEqual(r.returncode, 7)
        open(cf, "w").write("broken [toml"); r = subprocess.run(["bash", sh, "--apply"], capture_output=True, text=True, env=env); self.assertNotEqual(r.returncode, 0)

class CleanStateTests(unittest.TestCase):
    def run_clean(self, state, *args):
        tmp = tempfile.mkdtemp(); cfg = cfg_for(tmp); cfg["site"]["state_dir"] = state; cf = os.path.join(tmp, "coo.toml"); open(cf, "w").write(toml_for(cfg))
        return subprocess.run([sys.executable, os.path.join(TOOLS, "coo-clean.py"), "--apply", "--ctx", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture-ctx.json"), *args],
                              capture_output=True, text=True, env={**os.environ, "COO_CONFIG": cf, "HOME": tmp})
    def test_refuses_unsafe_state_dirs(self):

        for bad in ("/", "/tmp", os.path.realpath(os.path.expanduser("~"))):
            r = self.run_clean(bad, "all"); self.assertNotEqual(r.returncode, 0, bad); self.assertIn("refusing", r.stderr + r.stdout)
    def test_refuses_without_marker_and_accepts_with_it(self):
        state = os.path.join(tempfile.mkdtemp(), "a", "state"); os.makedirs(state)
        r = self.run_clean(state, "all"); self.assertNotEqual(r.returncode, 0); self.assertIn("marker", r.stderr)
        open(os.path.join(state, ".coo-state"), "w").close(); r = self.run_clean(state, "all"); self.assertEqual(r.returncode, 0, r.stderr)
    def test_ensure_state_creates_marker_only_when_safe(self):
        import coo_lib
        tmp = tempfile.mkdtemp(); cfg = cfg_for(tmp); self.assertTrue(coo_lib.ensure_state(cfg)); self.assertTrue(os.path.exists(os.path.join(cfg["site"]["state_dir"], ".coo-state")))
        cfg["site"]["state_dir"] = "/"; self.assertFalse(coo_lib.ensure_state(cfg))

class CleanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.cfg = cfg_for(self.tmp); self.m = load("coo-clean"); self.logs = []
        self.state = self.cfg["site"]["state_dir"]; os.makedirs(os.path.join(self.state, "product-a", "work"))
    def log(self, m): self.logs.append(m)
    def touch(self, rel, age_s, text="x", base=None):
        p = os.path.join(base or self.state, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(text)
        t = time.time() - age_s; os.utime(p, (t, t))
        d = os.path.dirname(p)
        while d != os.path.abspath(base or self.state) and len(d) > len(self.tmp): os.utime(d, (t, t)); d = os.path.dirname(d)
        return p

    def test_scratch_old_unlive_files_go_live_and_fresh_stay(self):
        old = self.touch("product-a/work/issue1-autofill-prompt.md", 30 * 86400)
        live = self.touch("product-a/work/issue2-autofill-prompt.md", 30 * 86400)
        fresh = self.touch("product-a/work/issue3-autofill-prompt.md", 60)
        self.m.scratch(self.cfg, ["author product-a issue2"], True, self.log)
        self.assertFalse(os.path.exists(old)); self.assertTrue(os.path.exists(live) and os.path.exists(fresh))
    def test_protected_paths_survive(self):
        ledger = self.touch("verdicts.jsonl", 90 * 86400, base=self.tmp); self.cfg["site"]["state_dir"] = self.tmp
        self.touch("mail/cto/inbox/x.md", 90 * 86400, base=self.tmp); self.touch("runs/r/a", 90 * 86400, base=self.tmp)
        self.m.scratch(self.cfg, [], True, self.log); self.assertTrue(os.path.exists(ledger))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "mail", "cto", "inbox", "x.md")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "runs", "r")))
    def test_review_outputs_referenced_by_the_ledger_survive(self):
        out = self.touch("product-a/work/issue9-reviewer.out", 90 * 86400); other = self.touch("product-a/work/issue8-reviewer.out", 90 * 86400)
        import coo_ledger
        coo_ledger.append(self.cfg, {"kind": "review", "repo": "product-a", "head": "a" * 40, "verdict": "PASS", "out": out})
        self.m.scratch(self.cfg, [], True, self.log); self.assertTrue(os.path.exists(out)); self.assertFalse(os.path.exists(other))
    def test_issue12_title_does_not_protect_issue123(self):
        p = self.touch("product-a/work/issue123-x.md", 30 * 86400); self.m.scratch(self.cfg, ["author product-a issue12"], True, self.log)
        self.assertFalse(os.path.exists(p))
    def test_dry_run_deletes_nothing_and_unknown_liveness_skips(self):
        p = self.touch("product-a/work/issue1-x.md", 30 * 86400)
        self.m.scratch(self.cfg, [], False, self.log); self.assertTrue(os.path.exists(p))
        self.m.scratch(self.cfg, None, True, self.log); self.assertTrue(os.path.exists(p))
    def test_stale_tmp_dir_and_leftover_tmp_file_but_not_active_dir(self):
        stale = self.touch("runs/r1/a.txt", 3 * 86400); active = self.touch("runs/r2/a.txt", 60); self.touch("runs/r2/b.txt", 3 * 86400)
        tmpf = self.touch("product-a/.x.tmp", 7200)
        self.m.scratch(self.cfg, [], True, self.log)
        self.assertFalse(os.path.exists(os.path.dirname(stale))); self.assertTrue(os.path.exists(active)); self.assertFalse(os.path.exists(tmpf))
    def test_symlinks_never_followed(self):
        outside = os.path.join(self.tmp, "outside"); os.makedirs(outside); keep = self.touch("f.txt", 99 * 86400, base=outside)
        os.makedirs(os.path.join(self.state, "runs", "r1")); os.symlink(outside, os.path.join(self.state, "runs", "r1", "lnk"))
        t = time.time() - 9 * 86400; os.utime(os.path.join(self.state, "runs", "r1"), (t, t))
        self.m.scratch(self.cfg, [], True, self.log); self.assertTrue(os.path.exists(keep))
    def test_log_rotation_keeps_tail_and_archives_head(self):
        os.makedirs(os.path.join(self.state, "logs")); p = os.path.join(self.state, "logs", "x.log")
        open(p, "w").write("".join(f"line {i:07d}\n" for i in range(700000)))   # about 8 MB
        ino = os.stat(p).st_ino; self.assertEqual(self.m.logs(self.cfg, True, self.log), 1)
        self.assertEqual(os.stat(p).st_ino, ino); self.assertLessEqual(os.path.getsize(p), 1048576)
        self.assertTrue(open(p).readline().startswith("line ")); self.assertEqual(len(os.listdir(os.path.join(self.state, "logs", "archive"))), 1)
    def test_mailbox_archives_old_read_notes_never_deletes(self):
        mb = self.cfg["site"]["mailbox_root"]; old = self.touch("cto/read/a.md", 40 * 86400, base=mb); new = self.touch("cto/read/b.md", 60, base=mb)
        unread = self.touch("cto/inbox/c.md", 90 * 86400, base=mb); self.touch("bad..seat/read/d.md", 90 * 86400, base=mb)
        self.assertEqual(self.m.mailbox(self.cfg, True, self.log), 1)
        self.assertFalse(os.path.exists(old)); self.assertTrue(os.path.exists(new) and os.path.exists(unread))
        found = [f for _, _, fs in os.walk(os.path.join(mb, "cto", "archive")) for f in fs]; self.assertEqual(found, ["a.md"])
    def test_disk_alarm_levels(self):
        self.cfg["tidy"] = {"disk_soft_gb": 10**9, "disk_hard_gb": 1}; self.assertEqual(self.m.disk(self.cfg, True, self.log), 1)
        self.assertTrue(os.path.exists(os.path.join(self.cfg["site"]["mailbox_root"], "cto", "inbox", "disk-alarm.md")))
        self.cfg["tidy"] = {"disk_soft_gb": 10**9, "disk_hard_gb": 10**9}; self.assertEqual(self.m.disk(self.cfg, False, self.log), 2)
        self.cfg["tidy"] = {"disk_soft_gb": 0, "disk_hard_gb": 0}; self.assertEqual(self.m.disk(self.cfg, False, self.log), 0)

if __name__ == "__main__": unittest.main()
