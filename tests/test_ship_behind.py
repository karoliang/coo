"""Behind PR shipping tests using a real bare remote and product clone."""
import json, os, subprocess, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from helpers import TOOLS

SPEC = "```\ntask_class: CAN\ntier: B\nallowed_files: src/a.py\ncheck: true\nexpect: ok\n```"

class BehindShipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.root = self.tmp / "src"; self.root.mkdir()
        self.remote = self.tmp / "product.git"
        self.git("init", "--bare", "-b", "main", str(self.remote), cwd=self.tmp)
        self.clone = self.root / "r"
        subprocess.check_call(["git", "clone", str(self.remote), str(self.clone)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.git("config", "user.name", "Test"); self.git("config", "user.email", "test@example.invalid")
        (self.clone / "src").mkdir(); (self.clone / "src/a.py").write_text("base\nmiddle\nstable\n")
        self.git("add", "."); self.git("commit", "-m", "base"); self.git("push", "origin", "main")
        self.base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-b", "feature")
        (self.clone / "src/a.py").write_text("base\nmiddle\npr addition\n")
        self.git("commit", "-am", "pr change"); self.git("push", "-u", "origin", "feature")
        self.old = self.git("rev-parse", "HEAD")
        subprocess.check_call(["git", "--git-dir", str(self.remote), "update-ref", "refs/pull/5/head", self.old])
        hook=self.remote/"hooks/post-receive"
        hook.write_text('#!/bin/sh\nwhile read old new ref; do [ "$ref" = refs/heads/feature ] && git --git-dir="' + str(self.remote) + '" update-ref refs/pull/5/head "$new"; done\n')
        hook.chmod(0o755)
        self.git("checkout", "main")
        self.author_wt = self.clone / ".worktrees/job"
        self.author_wt.parent.mkdir(parents=True)
        self.git("worktree", "add", str(self.author_wt), "feature")
        (self.clone / "README").write_text("main advance\n"); self.git("add", "README"); self.git("commit", "-m", "advance main"); self.git("push", "origin", "main")
        self.main = self.git("rev-parse", "HEAD")
        self.fake = self.tmp / "bin"; self.fake.mkdir()
        self.config = self.tmp / "coo.toml"
        self.config.write_text(f'''[site]\norg = "your-org"\nrepos_root = "{self.root}"\nstate_dir = "{self.tmp}/state"\nverdicts_file = "{self.tmp}/verdicts.jsonl"\ndecisions_log = "{self.tmp}/decisions.md"\nkill_switch = "{self.tmp}/disabled"\n[repos]\nnames = ["r"]\ncheck_command = "true"\n[repos.caps.default]\nauthor_live = 1\n[merge]\nmethod = "squash"\nbase_branch = "main"\nseat_merge = false\n[checks]\nrequired_fallback = ["coo-check"]\n[lanes]\nreviewer_lane = "reviewer"\nsecurity_lanes = ["security"]\nseat_review_lanes = ["reviewer"]\n[gates]\nloosening_regex = "codeowners"\n[lanes.commands]\nreviewer = "printf 'VERDICT: PASS %s\\\\n' \\\"$(git rev-parse HEAD)\\\""\n''')
        self.state = {"head": self.old, "rounds": 0, "always_behind": False, "review_fail": False,
                      "main": self.main, "old": self.old}
        self.state_path = self.tmp / "state.json"; self.write_state()
        gh = self.fake / "gh"
        gh.write_text('''#!/usr/bin/env python3
import json, os, subprocess, sys
d=os.environ["TEST_STATE"]; s=json.load(open(d)); a=sys.argv[1:]
open(d+".calls", "a").write(" ".join(a)+"\\n")
if a[:2]==["pr","view"]:
 fields=a[a.index("--json")+1].split(",") if "--json" in a else []
 head=subprocess.check_output(["git","--git-dir",s["remote"],"rev-parse","refs/heads/feature"],text=True).strip()
 state="BEHIND" if s["always_behind"] or head==s["old"] else "CLEAN"
 obj={"headRefOid":head,"headRefName":"feature","mergeStateStatus":state,"mergeable":"MERGEABLE","baseRefOid":s["main"],"statusCheckRollup":[{"name":"coo-check","conclusion":"SUCCESS"}],"title":"Closes #5","body":"Closes #5","files":[{"path":"src/a.py"}],"changedFiles":1,"baseRefName":"main"}
 print(json.dumps({k:v for k,v in obj.items() if k in fields})); sys.exit(0)
if a[0]=="api" and len(a)>1 and a[1].endswith("/files"): print("src/a.py"); sys.exit(0)
if a[0]=="api" and "statuses/" in a[1]: sys.exit(0)
if a[:2]==["api","-X"]: print("true\\n"+"d"*40); sys.exit(0)
if a[0]=="api":
 if "/issues/" in a[1]: print(json.dumps({"body":"```\\ntask_class: CAN\\ntier: B\\nallowed_files: src/a.py\\ncheck: true\\nexpect: ok\\n```","author_association":"OWNER","labels":[]})); sys.exit(0)
 print(json.dumps({"head":{"sha":s["old"],"ref":"feature","repo":{"full_name":"your-org/r"}},"base":{"ref":"main"}})); sys.exit(0)
sys.exit(0)
''')
        gh.chmod(0o755)
        self.write_state()
        self.ledger()

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *args], cwd=cwd or self.clone, text=True, stderr=subprocess.DEVNULL).strip()

    def write_state(self):
        self.state["remote"] = str(self.remote); self.state["main"] = self.main if hasattr(self, "main") else ""
        self.state_path.write_text(json.dumps(self.state))

    def ledger(self):
        import sys
        sys.path.insert(0, str(Path(TOOLS)))
        import coo_ledger as L
        cfg={"site":{"verdicts_file":str(self.tmp/"verdicts.jsonl"),"repos_root":str(self.root)}}
        L.record_author(cfg,"r","feature","author")
        out=self.tmp/"old.out"; out.write_text(f"verdict: PASS {self.old}\n")
        L.record_verdict(cfg,"r","5",self.old,"reviewer","reviewer","author",str(out))

    def run_ship(self):
        env={**os.environ,"COO_CONFIG":str(self.config),"TEST_STATE":str(self.state_path),"PATH":str(self.fake)+os.pathsep+os.environ["PATH"]}
        return subprocess.run(["bash",str(Path(TOOLS)/"coo-ship.sh"),"r","5",self.old,"note"],env=env,text=True,capture_output=True)

    def test_clean_behind_carries_checks_exact_head_merges_and_cleans_old_worktree(self):
        r=self.run_ship(); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        new=self.git("rev-parse","refs/remotes/origin/feature")
        parents=self.git("rev-list","--parents","-n","1",new).split()
        self.assertEqual(parents[1:], [self.old,self.main])
        self.assertIn(f"statuses/{new}",self.state_path.with_suffix(".json.calls").read_text())
        calls=self.state_path.with_suffix(".json.calls").read_text()
        self.assertIn(f"sha={new}",calls); self.assertNotIn("--force",calls)
        self.assertFalse(self.author_wt.exists())
        import sys
        sys.path.insert(0,str(Path(TOOLS))); import coo_ledger as L
        rows=L.rows({"site":{"verdicts_file":str(self.tmp/"verdicts.jsonl")}})
        carry=[x for x in rows if x.get("carried_from")]
        self.assertEqual((carry[0]["carried_from"],carry[0]["head"]),(self.old,new))

    def test_conflict_stops_without_push_merge_or_temp_worktree(self):
        self.git("checkout","main")
        (self.clone/"src/a.py").write_text("main conflicting\n"); self.git("commit","-am","conflict main"); self.git("push","origin","main")
        self.main=self.git("rev-parse","HEAD"); self.write_state()
        before=subprocess.check_output(["git","--git-dir",str(self.remote),"rev-parse","refs/heads/feature"],text=True).strip()
        r=self.run_ship(); self.assertNotEqual(r.returncode,0); self.assertIn("conflicts with main",r.stdout)
        after=subprocess.check_output(["git","--git-dir",str(self.remote),"rev-parse","refs/heads/feature"],text=True).strip()
        self.assertEqual(before,after); self.assertNotIn("pulls/5/merge",self.state_path.with_suffix(".json.calls").read_text())
        self.assertFalse(list((self.clone/".worktrees").glob("coo-ship-update-*")))

    def touch_pr_file_on_main(self):
        self.git("checkout", "main")
        (self.clone/"src/a.py").write_text("main changed\nmiddle\nstable\n")
        self.git("commit","-am","main touches PR file"); self.git("push","origin","main")
        self.main=self.git("rev-parse","HEAD"); self.write_state()

    def test_main_touch_runs_new_review_and_records_new_verdict(self):
        self.touch_pr_file_on_main()
        r=self.run_ship(); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("running a new review",r.stdout)
        import sys
        sys.path.insert(0,str(Path(TOOLS))); import coo_ledger as L
        rows=L.rows({"site":{"verdicts_file":str(self.tmp/"verdicts.jsonl")}})
        new=self.git("rev-parse","refs/remotes/origin/feature")
        self.assertFalse(any(x.get("carried_from") for x in rows))
        self.assertTrue(any(x.get("head")==new and x.get("kind")=="review" and x.get("reviewer","").startswith("reviewer:") for x in rows))

    def test_main_touch_and_failed_new_review_stops_before_merge(self):
        self.touch_pr_file_on_main()
        self.config.write_text(self.config.read_text().replace("VERDICT: PASS", "VERDICT: FAIL"))
        r=self.run_ship(); self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("new review failed",r.stdout)
        self.assertNotIn("pulls/5/merge",self.state_path.with_suffix(".json.calls").read_text())

    def test_three_round_limit_stops_without_merge_or_force(self):
        self.state["always_behind"]=True; self.write_state()
        r=self.run_ship(); self.assertNotEqual(r.returncode,0)
        self.assertIn("after 3 update rounds",r.stdout)
        calls=self.state_path.with_suffix(".json.calls").read_text()
        self.assertNotIn("pulls/5/merge",calls); self.assertNotIn("--force",calls)

if __name__ == "__main__": unittest.main()
