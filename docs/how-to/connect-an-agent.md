# Connect an agent program

coo does not include a model. It starts the agent program written in your
`coo.toml`. The lane command gets the prompt file path in `COO_PROMPT`. It
must run without questions, must not need a terminal, and must write its
final answer to standard output. coo captures that output for the lane.

The reference launcher starts each lane in a clean git worktree. The agent
can read and change files there. It also sees the variables listed in the
[setup reference](../setup.md#lanes).

Check that your program starts on its own first. These recipes were run on
2026-12-30.

## Claude Code

Tested with Claude Code `2.1.352` on 2026-12-30.

```bash
claude --version
```

You should see a version line. Install Claude Code and sign in before you
use it with coo.

`python3 tools/coo-init.py --agent-program claude` writes this lane command:

```toml
[lanes.commands]
author = "claude -p --dangerously-skip-permissions \"$(cat \"$COO_PROMPT\")\""
```

The flags run Claude Code without a prompt for permission. Use this only on
a computer and account you trust with the repositories coo can reach. The
same value is written for the `author-big`, `reviewer`, `spec`, and
`security` lanes.

## Codex

Tested with `codex-cli 0.180.0` on 2026-12-30.

```bash
codex --version
```

You should see a version line. Install Codex and sign in before you use it
with coo.

`python3 tools/coo-init.py --agent-program codex` writes this lane command:

```toml
[lanes.commands]
author = "codex exec --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check -C \"$COO_WORKTREE\" - < \"$COO_PROMPT\""
```

The flags let Codex change files in the worker worktree without asking. The
prompt goes in on standard input. The same value is written for the
`author-big`, `reviewer`, `spec`, and `security` lanes.

## Change only one lane

You can use one program for authors and another for reviewers. Edit the lane
line in `coo.toml`, then run `python3 tools/coo-doctor.py`. The doctor checks
that the command has valid shell syntax and that the first program is on
`PATH`. It does not start an agent.

For any other program, see [any other agent program](other-agent.md).
