"""End-to-end gate tests for coo-ship.sh against a fake `gh` that replays JSON from a temp directory."""
import json, os, shutil, stat, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from helpers import cfg_for, toml_for, TOOLS
import coo_ledger as L

H = "c" * 40
FAKE = """#!{py}
import json, os, sys
PR_FIELDS = set("additions assignees author autoMergeRequest baseRefName baseRefOid body changedFiles closed closedAt closingIssuesReferences comments commits createdAt deletions files fullDatabaseId headRefName headRefOid headRepository headRepositoryOwner id isCrossRepository isDraft labels latestReviews maintainerCanModify mergeCommit mergeStateStatus mergeable mergedAt mergedBy milestone number potentialMergeCommit projectCards projectItems reactionGroups reviewDecision reviewRequests reviews state statusCheckRollup title updatedAt url".split())
ISSUE_FIELDS = set("assignees author blockedBy blocking body closed closedAt closedByPullRequestsReferences comments createdAt id isPinned issueType labels milestone number parent projectCards projectItems reactionGroups state stateReason subIssues subIssuesSummary title updatedAt url".split())
def valid(allowed):
 if "--json" not in a: return True
 unknown = set(a[a.index("--json") + 1].split(",")) - allowed
 if unknown: print('Unknown JSON field: "' + sorted(unknown)[0] + '"', file=sys.stderr); return False
 return True
d = os.environ["FAKE_GH"]; a = sys.argv[1:]; st = json.load(open(d + "/state.json"))
open(d + "/calls.log", "a").write(" ".join(a) + "\\n")
if a[:2] == ["api", "-X"]:
 if st.get("merge_fail"): sys.exit(1)
 print("true"); print("m" * 40)
elif a[0] == "api" and a[1].endswith("/files"): print("\\n".join(st["files"]))
elif a[0] == "api" and "/issues/" in a[1]: print(json.dumps({{"body": st["issue"], "author_association": st.get("assoc", "OWNER"), "labels": []}}))
elif a[0] == "api": print(json.dumps({{"head": {{"sha": st["head"], "ref": "your-org/issue5", "repo": {{"full_name": st.get("head_repo", "your-org/r")}}}}, "base": {{"ref": st.get("base", "main")}}}}))
elif a[:2] == ["pr", "view"]:
 if not valid(PR_FIELDS): sys.exit(1)
 print(json.dumps({{"statusCheckRollup": st["checks"]}} if "statusCheckRollup" in a else {{"body": "Closes #5", "title": "t", "files": [{{"path": f}} for f in st["files"]], "changedFiles": st.get("changed", len(st["files"]))}}))
elif a[:2] == ["pr", "list"]:
 if not valid(PR_FIELDS): sys.exit(1)
 print("[]")
elif a[:2] == ["issue", "view"]:
 if not valid(ISSUE_FIELDS): sys.exit(1)
 print(json.dumps({{"body": st["issue"], "authorAssociation": st.get("assoc", "OWNER"), "labels": []}}))
"""
SPEC = "```\ntask_class: CAN\ntier: B\nallowed_files: src/a.py\ncheck: true\nexpect: ok\n```"
EXTRA = '[merge]\nmethod = "squash"\nseat_merge = false\n[checks]\nadvisory_suffix = "[advisory]"\n[gates]\nloosening_regex = "(codeowners)"\n[lanes2]\n'

class ShipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.cfg = cfg_for(self.tmp); self.gh = os.path.join(self.tmp, "fakebin"); os.makedirs(self.gh)
        t = toml_for(self.cfg).replace('[lanes]\n', '[lanes]\nseat_review_lanes = ["reviewer"]\nsecurity_lanes = ["security"]\n') + EXTRA.replace("[lanes2]\n", "")
        self.cf = os.path.join(self.tmp, "coo.toml"); open(self.cf, "w").write(t)
        p = os.path.join(self.gh, "gh"); open(p, "w").write(FAKE.format(py=sys.executable)); os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
        self.state = {"head": H, "files": ["src/a.py"], "issue": SPEC, "checks": [{"name": "build", "conclusion": "SUCCESS"}]}
        L.record_author(self.cfg, "r", "your-org/issue5", "author:r:issue5")
    def verdict(self, reviewer="rev1", kind="review", verdict="PASS", lane=None):
        head = self.state["head"]
        out = os.path.join(self.tmp, f"{kind}-{reviewer}.txt"); open(out, "w").write(f"verdict: {verdict} {head}\n")
        L.record_verdict(self.cfg, "r", "5", head, lane or ("security" if kind == "security" else "reviewer"), reviewer, "author:r:issue5", out, kind)
    def ship(self, note="n", env=None, cwd=None, head=H):
        json.dump(self.state, open(os.path.join(self.tmp, "state.json"), "w"))
        e = {**os.environ, "COO_CONFIG": self.cf, "FAKE_GH": self.tmp, "PATH": self.gh + os.pathsep + os.environ["PATH"], **(env or {})}
        return subprocess.run(["bash", os.path.join(TOOLS, "coo-ship.sh"), "r", "5", head, note], capture_output=True, text=True, env=e, cwd=cwd)
    def merged(self): return "-X PUT" in (open(os.path.join(self.tmp, "calls.log")).read() if os.path.exists(os.path.join(self.tmp, "calls.log")) else "")

    def test_all_gates_pass_merges_with_exact_sha(self):
        self.verdict(); r = self.ship(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertTrue(self.merged())
        self.assertIn(f"sha={H}", open(os.path.join(self.tmp, "calls.log")).read())

    def worktree_fixture(self, different=False, dirty=False, remote_ahead=False):
        repos_root = Path(self.cfg["site"]["repos_root"])
        repos_root.mkdir(parents=True, exist_ok=True)
        remote = Path(self.tmp) / "product.git"
        subprocess.check_call(["git", "init", "--bare", "-b", "main", str(remote)], stdout=subprocess.DEVNULL)
        clone = repos_root / "r"
        subprocess.check_call(["git", "clone", str(remote), str(clone)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with (clone / ".git" / "info" / "exclude").open("a", encoding="utf-8") as exclude:
            exclude.write("\n.worktrees/\n")
        def git(*args):
            return subprocess.check_output(["git", "-C", str(clone), *args], text=True).strip()
        git("config", "user.name", "Test")
        git("config", "user.email", "test@example.invalid")
        (clone / "file").write_text("one\n", encoding="utf-8")
        git("add", "file"); git("commit", "-m", "one")
        old = git("rev-parse", "HEAD")
        (clone / "file").write_text("two\n", encoding="utf-8")
        git("commit", "-am", "two")
        merged = git("rev-parse", "HEAD")
        git("push", "-u", "origin", "main")
        origin_tip = merged
        if remote_ahead:
            (clone / "file").write_text("three\n", encoding="utf-8")
            git("commit", "-am", "three")
            git("push", "origin", "main")
            origin_tip = git("rev-parse", "HEAD")
            git("reset", "--hard", merged)
        worktree = clone / ".worktrees" / "job"
        worktree.parent.mkdir()
        git("worktree", "add", "--detach", str(worktree), old if different else merged)
        if dirty:
            (worktree / "dirty").write_text("pending\n", encoding="utf-8")
        self.state["head"] = merged
        with open(self.cf, "a", encoding="utf-8") as config:
            config.write("\n[tidy]\nworktree_dir = \".worktrees\"\n")
        self.verdict()
        return clone, worktree, merged, origin_tip

    def test_successful_merge_removes_clean_worktree_at_merged_head(self):
        clone, worktree, _, _ = self.worktree_fixture()
        r = self.ship(cwd=Path(self.tmp), head=self.state["head"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(worktree.exists())
        self.assertTrue(clone.exists())

    def test_successful_merge_keeps_dirty_worktree(self):
        clone, worktree, _, _ = self.worktree_fixture(dirty=True)
        r = self.ship(cwd=clone, head=self.state["head"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(worktree.exists())
        self.assertIn("working tree is dirty", r.stdout)

    def test_successful_merge_keeps_worktree_at_different_head(self):
        clone, worktree, _, _ = self.worktree_fixture(different=True)
        r = self.ship(cwd=clone, head=self.state["head"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(worktree.exists())
        self.assertIn("HEAD differs", r.stdout)

    def test_failed_merge_removes_nothing(self):
        clone, worktree, _, _ = self.worktree_fixture()
        self.state["merge_fail"] = True
        r = self.ship(cwd=clone, head=self.state["head"])
        self.assertEqual(r.returncode, 2)
        self.assertTrue(worktree.exists())

    def test_worktree_remove_failure_after_merge_is_warning(self):
        clone, worktree, _, _ = self.worktree_fixture()
        wrapper = Path(self.tmp) / "git-wrapper"
        wrapper.mkdir()
        real_git = shutil.which("git")
        git = wrapper / "git"
        git.write_text(
            "#!/bin/sh\n"
            'case "$*" in *"worktree remove"*) exit 1;; esac\n'
            f'exec "{real_git}" "$@"\n',
            encoding="utf-8",
        )
        git.chmod(0o755)
        path = os.pathsep.join((str(wrapper), self.gh, os.environ["PATH"]))
        r = self.ship(cwd=clone, head=self.state["head"], env={"PATH": path})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.merged())
        self.assertTrue(worktree.exists())
        self.assertIn("warning: could not remove clean merged worktree", r.stderr)

    def test_clean_base_fast_forwards_after_merge(self):
        clone, _, merged, origin_tip = self.worktree_fixture(remote_ahead=True)
        self.assertNotEqual(merged, origin_tip)
        r = self.ship(cwd=Path(self.tmp), head=self.state["head"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        actual = subprocess.check_output(["git", "-C", str(clone), "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(actual, origin_tip)

    def test_dirty_product_clone_skips_fast_forward_with_one_note(self):
        clone, _, merged, _ = self.worktree_fixture(remote_ahead=True)
        (clone / "uncommitted").write_text("dirty\n", encoding="utf-8")
        r = self.ship(cwd=Path(self.tmp), head=self.state["head"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("note:"), 1)
        self.assertIn("product clone", r.stdout)
        actual = subprocess.check_output(["git", "-C", str(clone), "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(actual, merged)
    def test_no_verdict_refuses(self):
        r = self.ship(); self.assertEqual(r.returncode, 4); self.assertFalse(self.merged())
    def test_self_review_cannot_be_recorded_and_author_reviewer_does_not_count(self):
        with self.assertRaises(ValueError): L.record_verdict(self.cfg, "r", "5", H, "reviewer", "x", "x", os.path.join(self.tmp, "none"), "review")
        L.record_author(self.cfg, "r", "your-org/issue5", "rev1"); self.verdict("rev1")   # reviewer is also a recorded author
        self.assertEqual(self.ship().returncode, 4)
    def test_missing_spec_refuses(self):
        self.verdict(); self.state["issue"] = "no spec here"; r = self.ship(); self.assertEqual(r.returncode, 5); self.assertFalse(self.merged())
    def test_file_outside_allowed_files_refuses_and_note_word_cannot_override(self):
        self.verdict(); self.state["files"] = ["src/a.py", "src/b.py"]
        self.assertEqual(self.ship("ALLOW_EXTRA: pls", env={}).returncode, 5)               # env var missing
        self.assertEqual(self.ship("just a note", env={"COO_ALLOW_EXTRA": "1"}).returncode, 5)  # prefix missing
        r = self.ship("ALLOW_EXTRA: reviewed", env={"COO_ALLOW_EXTRA": "1"}); self.assertEqual(r.returncode, 0); self.assertIn("override", r.stderr)
    def test_red_or_missing_ci_refuses(self):
        self.verdict(); self.state["checks"] = [{"name": "build", "conclusion": "FAILURE"}]; self.assertEqual(self.ship().returncode, 6)
        self.state["checks"] = []; self.assertEqual(self.ship().returncode, 6); self.assertFalse(self.merged())
    def set_required(self, names):
        text = open(self.cf, encoding="utf-8").read().replace(
            'advisory_suffix = "[advisory]"', 'advisory_suffix = "[advisory]"\nrequired_fallback = ' + json.dumps(names)
        )
        open(self.cf, "w", encoding="utf-8").write(text)
    def test_empty_pr_refused_at_gate(self):
        self.verdict(); self.state["files"] = []; self.state["changed"] = 0
        r = self.ship()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr); self.assertFalse(self.merged())
        self.assertIn("no changed files", r.stdout + r.stderr)
    def test_empty_pr_cannot_use_outside_files_override(self):
        self.verdict(); self.state["files"] = []; self.state["changed"] = 0
        r = self.ship("ALLOW_EXTRA: reviewed", env={"COO_ALLOW_EXTRA": "1"})
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr); self.assertFalse(self.merged())
    def test_missing_or_failing_required_check_refused_at_gate(self):
        self.verdict(); self.set_required(["build", "test"])
        self.state["checks"] = [{"name": "build", "conclusion": "SUCCESS"}]
        r = self.ship(); self.assertEqual(r.returncode, 6, r.stdout + r.stderr); self.assertFalse(self.merged())
        self.assertIn("allowed-files: checks not green", r.stdout)
        self.state["checks"] = [{"name": "build", "conclusion": "SUCCESS"}, {"name": "test", "conclusion": "FAILURE"}]
        r = self.ship(); self.assertEqual(r.returncode, 6, r.stdout + r.stderr); self.assertFalse(self.merged())
        self.assertIn("allowed-files: checks not green", r.stdout)
    def test_outside_override_does_not_bypass_missing_checks(self):
        self.verdict(); self.set_required(["build", "test"])
        self.state["files"] = ["src/a.py", "src/b.py"]
        self.state["checks"] = [{"name": "build", "conclusion": "SUCCESS"}]
        r = self.ship("ALLOW_EXTRA: reviewed", env={"COO_ALLOW_EXTRA": "1"})
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr); self.assertFalse(self.merged())
        self.assertIn("REFUSED: required CI is not green", r.stdout)
    def test_advisory_check_failure_ignored_when_required_is_empty(self):
        self.verdict()
        self.state["checks"] = [{"name": "build", "conclusion": "SUCCESS"}, {"name": "lint [advisory]", "conclusion": "FAILURE"}]
        r = self.ship(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertTrue(self.merged())
    def test_non_advisory_check_failure_refuses_when_required_is_empty(self):
        self.verdict()
        self.state["checks"] = [{"name": "build", "conclusion": "SUCCESS"}, {"name": "lint", "conclusion": "FAILURE"}]
        r = self.ship(); self.assertEqual(r.returncode, 6, r.stdout + r.stderr); self.assertFalse(self.merged())
        self.assertIn("allowed-files: checks not green: lint", r.stdout)
    def test_normal_pr_with_green_required_checks_passes(self):
        self.verdict(); self.set_required(["build"])
        r = self.ship(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertTrue(self.merged())
    def test_head_moved_refuses(self):
        self.verdict(); self.state["head"] = "d" * 40; self.assertEqual(self.ship().returncode, 1)
    def test_tier_c_needs_security_verdict_not_a_word(self):
        self.state["files"] = ["src/auth/x.py"]; self.state["issue"] = SPEC.replace("src/a.py", "src/auth/x.py"); self.verdict()
        self.assertEqual(self.ship("security ok security").returncode, 4)
        self.verdict("sec0", "security", lane="reviewer"); self.assertEqual(self.ship().returncode, 4)   # wrong lane does not count
        self.verdict("sec1", "security"); self.assertEqual(self.ship().returncode, 0)
    def test_tier_c_refused_when_no_security_lane_configured(self):
        self.state["files"] = ["src/auth/x.py"]; self.state["issue"] = SPEC.replace("src/a.py", "src/auth/x.py"); self.verdict(); self.verdict("sec1", "security")
        txt = open(self.cf).read().replace('security_lanes = ["security"]\n', ""); open(self.cf, "w").write(txt)
        r = self.ship(); self.assertEqual(r.returncode, 4, r.stdout + r.stderr); self.assertIn("security_lanes", r.stdout); self.assertFalse(self.merged())
    def test_configured_repo_glob_makes_seat_merge_refuse_tier_c(self):
        self.state["files"] = ["src/product/critical.py"]
        self.state["issue"] = SPEC.replace("src/a.py", "src/product/critical.py")
        with open(self.cf, "a", encoding="utf-8") as config:
            config.write('\n[tier.repo_globs]\n"your-org/r" = ["src/product/**"]\n')
        txt = open(self.cf, encoding="utf-8").read().replace("seat_merge = false", "seat_merge = true")
        open(self.cf, "w", encoding="utf-8").write(txt)
        r = self.ship(env={"COO_SEAT": "1"})
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        self.assertIn("tier C is CTO-stamped", r.stdout)
        self.assertFalse(self.merged())
    def test_malformed_repo_globs_refuse_before_merge_gates(self):
        cases = (
            ("\n[tier]\nrepo_globs = \"not a table\"\n", "tier.repo_globs must be a table"),
            ("\n[tier.repo_globs]\n\"your-org/r\" = \"not a list\"\n", "tier.repo_globs.your-org/r must be a list of strings"),
        )
        for config_text, message in cases:
            with self.subTest(message=message):
                with open(self.cf, "a", encoding="utf-8") as config:
                    config.write(config_text)
                r = self.ship(env={"COO_SEAT": "1"})
                self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(message, r.stderr)
                self.assertFalse(self.merged())
                # Restore the baseline config for the next malformed shape.
                t = toml_for(self.cfg).replace('[lanes]\n', '[lanes]\nseat_review_lanes = ["reviewer"]\nsecurity_lanes = ["security"]\n') + EXTRA.replace("[lanes2]\n", "")
                with open(self.cf, "w", encoding="utf-8") as config:
                    config.write(t)
    def test_untrusted_ticket_and_truncated_file_list_refuse(self):
        self.verdict(); self.state["assoc"] = "NONE"; self.assertEqual(self.ship().returncode, 5)
        self.state["assoc"] = "OWNER"; self.state["changed"] = 150; self.assertEqual(self.ship().returncode, 5); self.assertFalse(self.merged())
    def test_wrong_base_or_fork_head_refuses(self):
        self.verdict(); self.state["base"] = "release"; self.assertEqual(self.ship().returncode, 1)
        self.state["base"] = "main"; self.state["head_repo"] = "stranger/r"; self.assertEqual(self.ship().returncode, 1); self.assertFalse(self.merged())
    def test_unreadable_config_fails_closed(self):
        self.verdict(); open(self.cf, "w").write("not [valid toml")
        self.assertNotEqual(self.ship().returncode, 0); self.assertFalse(self.merged())
    def test_kill_switch(self):
        self.verdict(); open(self.cfg["site"]["kill_switch"], "w").close(); self.assertEqual(self.ship().returncode, 7); self.assertFalse(self.merged())
    def test_bad_args(self):
        self.assertEqual(subprocess.run(["bash", os.path.join(TOOLS, "coo-ship.sh"), "r", "5", "xyz"], capture_output=True, env={**os.environ, "COO_CONFIG": self.cf}).returncode, 1)

    def test_unknown_issue_json_field_is_refused(self):
        json.dump(self.state, open(os.path.join(self.tmp, "state.json"), "w"))
        e = {**os.environ, "FAKE_GH": self.tmp, "PATH": self.gh + os.pathsep + os.environ["PATH"]}
        r = subprocess.run([os.path.join(self.gh, "gh"), "issue", "view", "5", "--json", "authorAssociation"], capture_output=True, text=True, env=e)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Unknown JSON field: "authorAssociation"', r.stderr)

if __name__ == "__main__": unittest.main()
