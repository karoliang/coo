import os
import pathlib
import subprocess
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "coo-lane-reference.sh"


class LaneReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.repos = self.root / "repos"
        self.state = self.root / "state"
        self.repos.mkdir()
        self.remote = self.root / "remote.git"
        subprocess.run(["git", "init", "--bare", str(self.remote)], check=True, capture_output=True)
        self.repo = self.repos / "sample"
        subprocess.run(["git", "clone", str(self.remote), str(self.repo)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "checkout", "-b", "main"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.name", "Test User"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.email", "test@example.invalid"], check=True)
        (self.repo / "README").write_text("fixture\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "README"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-m", "initial"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "push", "-u", "origin", "main"], check=True, capture_output=True)
        self.prompt = self.root / "prompt.md"
        self.prompt.write_text("do the harmless fixture task\n")
        self.config = self.root / "coo.toml"
        self.gates = []
        self.write_config('printf "lane=%s repo=%s tag=%s prompt=%s worktree=%s\\n" "$COO_LANE" "$COO_REPO" "$COO_TAG" "$COO_PROMPT" "$COO_WORKTREE"')

    def tearDown(self):
        for gate in self.gates:
            gate.touch(exist_ok=True)
        self.tmp.cleanup()

    def new_gate(self):
        gate = self.root / f"gate-{len(self.gates)}"
        self.gates.append(gate)
        return gate

    def gate_command(self, gate):
        return (
            'printf "lane=%s repo=%s tag=%s prompt=%s worktree=%s\\n" "$COO_LANE" "$COO_REPO" "$COO_TAG" "$COO_PROMPT" "$COO_WORKTREE"; '
            f'i=0; while [ ! -f "{gate}" ] && [ "$i" -lt 1500 ]; do sleep 0.02; i=$((i+1)); done'
        )

    def write_config(self, command=None):
        lane = f'\n[lanes.commands]\nauthor = {command!r}\n' if command is not None else "\n[lanes.commands]\n"
        self.config.write_text(
            f'[site]\norg = "example-org"\nrepos_root = "{self.repos}"\nstate_dir = "{self.state}"\n'
            f'[lanes]\nspawn_cmd = "tools/coo-lane-reference.sh spawn"\nlist_cmd = "tools/coo-lane-reference.sh list"\nauthor_lane = "author"\nauthor_lane_big = "author-big"\n'
            + lane
        )

    def run_tool(self, *args):
        env = os.environ.copy()
        env["COO_CONFIG"] = str(self.config)
        return subprocess.run(["bash", str(SCRIPT), *map(str, args)], cwd=ROOT, env=env, capture_output=True, text=True)

    def wait_for_workers(self):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if not self.run_tool("list").stdout.strip():
                return
            time.sleep(0.03)
        self.fail("worker did not finish before the deadline")

    def wait_for_file(self, path):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if path.is_file():
                return
            time.sleep(0.03)
        self.fail(f"file was not created before the deadline: {path.name}")

    def test_spawn_creates_branch_worktree_output_and_list_registration(self):
        gate = self.new_gate()
        self.write_config(self.gate_command(gate))
        result = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(result.returncode, 0, result.stderr)
        worktree = self.repo / ".worktrees" / "issue-4-author"
        self.assertTrue(worktree.is_dir())
        branch = subprocess.check_output(["git", "-C", str(worktree), "branch", "--show-current"], text=True).strip()
        self.assertEqual(branch, "example-org/issue-4")
        out = self.state / "sample" / "work" / "issue-4-author.out"
        self.wait_for_file(out)
        listing = self.run_tool("list")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertEqual(listing.stdout.strip(), "author sample issue-4")
        gate.touch()
        self.wait_for_workers()
        contents = out.read_text()
        self.assertIn(f"prompt={self.prompt}", contents)
        self.assertIn(f"worktree={worktree}", contents)
        listing = self.run_tool("list")
        self.assertEqual(listing.stdout, "")
        entries = list((self.state / "lane-workers").glob("*"))
        self.assertEqual(entries, [])

    def test_worker_env_drops_inherited_coo_vars(self):
        self.write_config('printenv > "$COO_OUT"')
        env = os.environ.copy()
        env["COO_CONFIG"] = str(self.config)
        env["COO_EXTRA"] = "inherited-extra"
        result = subprocess.run(
            ["bash", str(SCRIPT), "spawn", "author", "sample", "issue-21", str(self.prompt)],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.wait_for_workers()

        worktree = self.repo / ".worktrees" / "issue-21-author"
        out = self.state / "sample" / "work" / "issue-21-author.out"
        worker_env = dict(line.split("=", 1) for line in out.read_text().splitlines())
        self.assertNotIn("COO_CONFIG", worker_env)
        self.assertNotIn("COO_EXTRA", worker_env)
        self.assertEqual(
            {name for name in worker_env if name.startswith("COO_")},
            {"COO_PROMPT", "COO_OUT", "COO_LANE", "COO_REPO", "COO_TAG", "COO_WORKTREE"},
        )
        self.assertEqual(worker_env["COO_PROMPT"], str(self.prompt))
        self.assertEqual(worker_env["COO_OUT"], str(out))
        self.assertEqual(worker_env["COO_LANE"], "author")
        self.assertEqual(worker_env["COO_REPO"], "sample")
        self.assertEqual(worker_env["COO_TAG"], "issue-21")
        self.assertEqual(worker_env["COO_WORKTREE"], str(worktree))

    def test_foreign_coo_placeholders_expand_in_worker_shell(self):
        self.write_config(
            'printf "prompt=%s\\nlane=%s\\nrepo=%s\\ntag=%s\\nout=%s\\nworktree=%s\\n" '
            '"$COO_PROMPT" "$COO_LANE" "$COO_REPO" "$COO_TAG" "$COO_OUT" "$COO_WORKTREE"'
        )
        env = os.environ.copy()
        env.update({
            "COO_CONFIG": str(self.config),
            "COO_PROMPT": "/foreign/prompt",
            "COO_LANE": "foreign-lane",
            "COO_WORKTREE": "/foreign/worktree",
            "COO_REPO": "foreign-repo",
            "COO_TAG": "foreign-tag",
            "COO_OUT": "/foreign/output",
        })
        result = subprocess.run(
            ["bash", str(SCRIPT), "spawn", "author", "sample", "issue-31", str(self.prompt)],
            cwd=ROOT, env=env, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.wait_for_workers()
        worktree = self.repo / ".worktrees" / "issue-31-author"
        out = self.state / "sample" / "work" / "issue-31-author.out"
        self.assertEqual(out.read_text(),
                         f"prompt={self.prompt}\nlane=author\nrepo=sample\ntag=issue-31\n"
                         f"out={out}\nworktree={worktree}\n")

    def test_missing_lane_command_exits_two(self):
        self.write_config()
        result = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(result.returncode, 2)

    def test_author_spawn_requires_allowed_local_identity(self):
        subprocess.run(["git", "-C", str(self.repo), "config", "--local", "--unset", "user.email"], check=True)
        missing = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(missing.returncode, 2, missing.stderr)
        self.assertIn("git -C", missing.stderr)
        self.assertIn("config user.name", missing.stderr)
        self.assertIn("config user.email", missing.stderr)
        self.assertIn("noreply@users.noreply.github.com", missing.stderr)
        self.assertEqual(len([line for line in missing.stderr.splitlines() if line.strip()]), 1)
        self.assertFalse((self.repo / ".worktrees" / "issue-4-author").exists())

        allowed_authors = self.repo / ".github" / "allowed-authors.txt"
        allowed_authors.parent.mkdir()
        allowed_authors.write_text("# approved patterns\n\ncoo@example.invalid\n*@users.noreply.github.com\n")
        subprocess.run(["git", "-C", str(self.repo), "config", "--local", "user.email", "blocked@example.invalid"], check=True)
        disallowed = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(disallowed.returncode, 2, disallowed.stderr)
        self.assertFalse((self.repo / ".worktrees" / "issue-4-author").exists())

        subprocess.run(["git", "-C", str(self.repo), "config", "--local", "user.email", "worker@users.noreply.github.com"], check=True)
        allowed = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        self.wait_for_workers()

        source = (ROOT / "tools" / "coo-autofill.py").read_text()
        prompt = source.split('PROMPT = """', 1)[1].split('"""', 1)[0]
        self.assertLess(prompt.index("Commit your changes first"), prompt.index("run the ticket check"))

    def test_unavailable_agent_exits_two(self):
        self.write_config("not-a-real-coo-agent-command --prompt-file '$COO_PROMPT'")
        result = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(result.returncode, 2)

    def test_unsafe_tag_and_missing_prompt_are_rejected(self):
        unsafe = self.run_tool("spawn", "author", "sample", "../escape", self.prompt)
        missing = self.run_tool("spawn", "author", "sample", "issue-4", self.root / "missing.md")
        self.assertNotEqual(unsafe.returncode, 0)
        self.assertNotEqual(missing.returncode, 0)

    def test_clean_existing_worktree_is_reused_and_output_updated(self):
        self.write_config('printf "first run\\n"')
        first = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(first.returncode, 0, first.stderr)
        worktree = self.repo / ".worktrees" / "issue-4-author"
        branch = subprocess.check_output(["git", "-C", str(worktree), "branch", "--show-current"], text=True).strip()
        self.wait_for_workers()

        self.write_config('printf "second run\\n"')
        second = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.wait_for_workers()

        self.assertTrue(worktree.is_dir())
        self.assertEqual(subprocess.check_output(["git", "-C", str(worktree), "branch", "--show-current"], text=True).strip(), branch)
        self.assertEqual(branch, "example-org/issue-4")
        out = self.state / "sample" / "work" / "issue-4-author.out"
        self.assertEqual(out.read_text(), "second run\n")

    def test_separate_clone_at_expected_worktree_path_is_refused(self):
        worktree = self.repo / ".worktrees" / "issue-4-author"
        worktree.parent.mkdir(parents=True)
        subprocess.run(["git", "clone", str(self.remote), str(worktree)], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", str(worktree), "checkout", "-b", "example-org/issue-4"],
            check=True,
            capture_output=True,
        )

        result = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)

        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn("not a registered worktree", result.stderr)

    def test_symlink_at_expected_worktree_path_is_refused(self):
        target = self.root / "separate-clone"
        subprocess.run(["git", "clone", str(self.remote), str(target)], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", str(target), "checkout", "-b", "example-org/issue-4"],
            check=True,
            capture_output=True,
        )
        worktree = self.repo / ".worktrees" / "issue-4-author"
        worktree.parent.mkdir(parents=True)
        worktree.symlink_to(target, target_is_directory=True)

        result = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)

        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn("worktree path is a symlink", result.stderr)

    def test_dirty_existing_worktree_is_refused(self):
        self.write_config('printf "done\\n"')
        self.assertEqual(self.run_tool("spawn", "author", "sample", "issue-4", self.prompt).returncode, 0)
        self.wait_for_workers()
        worktree = self.repo / ".worktrees" / "issue-4-author"
        (worktree / "untracked").write_text("dirty\n")
        result = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn("worktree is dirty", result.stderr)

    def test_live_worker_holds_existing_worktree(self):
        gate = self.new_gate()
        self.write_config(self.gate_command(gate))
        first = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.run_tool("spawn", "author", "sample", "issue-4", self.prompt)
        self.assertEqual(second.returncode, 4, second.stderr)
        self.assertIn("held by a live worker", second.stderr)
        gate.touch()
        self.wait_for_workers()

    def test_dot_and_dotdot_names_are_refused(self):
        for position in range(3):
            for value in (".", ".."):
                args = ["author", "sample", "issue-4"]
                args[position] = value
                with self.subTest(position=position, value=value):
                    result = self.run_tool("spawn", *args, self.prompt)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("letters, digits", result.stderr)


if __name__ == "__main__":
    unittest.main()
