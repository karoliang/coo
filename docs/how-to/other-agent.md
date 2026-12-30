# Use any other agent program

If your program is not Claude Code or Codex, write its non-interactive
command in `coo.toml`. coo does not need a special adapter. It runs the
command as a shell command in the worker worktree.

The command must follow these rules:

- Read the prompt from the file named by `COO_PROMPT`.
- Run without asking questions and without a terminal.
- Write the final answer to standard output. coo saves it to the file named by `COO_OUT`.
- Exit 0 on success.
- Stay inside the current folder when it changes files.

The command gets these variables: `COO_PROMPT`, `COO_OUT`, `COO_LANE`,
`COO_REPO`, `COO_TAG`, and `COO_WORKTREE`. Other variables from the shell
that starts coo are passed through, except variables whose names start with
`COO_`.

Put the command in every lane you use. A lane name is a key under
`[lanes.commands]`:

```toml
[lanes.commands]
author = "your-agent --prompt-file \"$COO_PROMPT\""
author-big = "your-agent --prompt-file \"$COO_PROMPT\""
reviewer = "your-agent --prompt-file \"$COO_PROMPT\""
spec = "your-agent --prompt-file \"$COO_PROMPT\""
security = "your-agent --prompt-file \"$COO_PROMPT\""
```

Replace `your-agent --prompt-file` with your program's non-interactive
command. Keep `"$COO_PROMPT"` quoted so a path with spaces works.

If your program only takes the prompt as an argument, use the command
substitution shown in [the Claude Code recipe](connect-an-agent.md#claude-code).
If it reads standard input, use the redirection shown in
[the Codex recipe](connect-an-agent.md#codex).

## Test the command first

Run your program once by itself, in a throwaway folder, with a short prompt.
Use the same command shape that you plan to put in `coo.toml`. A small
stand-in command below shows the shape; replace it with your program.

```bash
COO_PROMPT="$(mktemp)"
printf '%s\n' 'Reply with OK.' > "$COO_PROMPT"
your-agent --prompt-file "$COO_PROMPT"
rm -f "$COO_PROMPT"
```

The command should print an answer and exit without waiting for input. If it
opens a menu or asks for permission, change its flags first.

Then run the doctor:

```bash
python3 tools/coo-doctor.py
```

The lane line should start with `OK` and say the program was found. The
doctor does not run your program. The first real ticket runs it. If a lane
fails, read `$HOME/.coo/state/<repo>/work/` for the saved prompt and output.
See [lanes](../lanes.md) for the full lane contract.
