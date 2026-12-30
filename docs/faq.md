# Frequently asked questions

Short answers about safety, cost, your rights, and what coo never does. Where a claim is about what coo does, you can check it in the scripts under `tools/`.

## Is coo safe to run?

coo is local scripts, not a hosted service. It runs with your user account and your `gh` login, so give it only repositories you are willing to let an agent change.

- coo merges only through `tools/coo-ship.sh`. It checks the exact head, the ticket spec and `allowed_files`, required CI, and a recorded independent review. Tier C also needs a recorded security verdict, and tier C goes to the CTO for the stamp and merge: a seat merge refuses tier C and files for-stamp.
- A reviewer must be a different session from the recorded author. Self-review is refused in code.
- Automation ignores tickets from strangers unless the author is an owner, member or collaborator, or the ticket has the trust label.
- A kill switch file stops the coo tools listed under [Can I stop it in a hurry?](#can-i-stop-it-in-a-hurry) before they act. Some tools do not check the switch: `coo-init`, `coo-check-post`, `coo-apply-guard` and `coo-lane-reference.sh`.
- coo does not sandbox your agent. The agent command you configure runs with the permissions you give it. Use a command and account you trust.
- Read `SECURITY.md` before using coo on a repository you care about. Report problems privately as that file says.

## Does coo send my code anywhere?

No. There is no telemetry and no coo server. coo calls GitHub through `gh` and starts the agent command you configured. The agent program may send data to its own model provider under your agreement with that provider. `tools/coo-demo.py` and the tests run offline with stand-ins.

## What does it cost?

coo is free under the MIT license. It includes no model and no paid service. Your costs come from what you already use:

- a GitHub account and any plan you choose;
- the agent program and model you configure, billed by that provider;
- the machine where coo runs.

You control how many workers start with `[repos.caps]`, and how often the loops run with your timer settings. See [limits and costs](how-to/limits-and-costs.md). coo makes no promise about your bill; check your agent provider's usage page.

## What rights do I keep?

- The code is MIT licensed. You may use, change and share it under those terms; see `LICENSE`.
- Your repositories, code, tickets and pull requests stay yours and stay on GitHub.
- Your local configuration, mailbox and verdict ledger stay in files on your machine.
- Removing coo deletes only the local folders and timer lines listed in [remove coo](how-to/remove-coo.md). It does not delete GitHub repositories, labels, branch protection or pull requests.

## What does coo never do?

- It never includes a model or asks for a model key. You bring the agent command.
- It never force-pushes and never merges with an admin override.
- It never approves an owner gate for you: money, paid services, credentials, legal text, production beyond a normal accept, app grants, sudo or lowering a security floor.
- It never counts a review from the author's own session.
- It never sends an untrusted issue to a spec or author worker.
- It never stores a password or token in its own files. GitHub login stays with `gh`.
- It never merges a pull request without the gates in `coo-ship`; a missing ticket spec is a refusal, not a warning.

## Can coo read my secrets?

coo reads the files you point it at: your config, clones and state folder. It does not ask for passwords or tokens and does not log in to a secret manager. Keep secrets out of tickets, prompts and config files. Text that coo puts into prompts or logs passes a redaction helper, but redaction is a safety net, not permission to paste secrets.

## Who is coo for?

Developers and small teams who already use GitHub and a coding-agent command, and who are willing to run scripts locally. It is not a hosted service, has no graphical app and includes no model. If you do not want to run commands in a terminal, coo is not the right tool yet.

## Is coo ready for every project?

coo is pre-1.0 (see `VERSION`). The offline tests cover the loops, gates and guides; live use still depends on your repository, branch protection and agent command. Try it on the practice repository in [getting started](getting-started.md) first, and read [how coo works](how-coo-works.md) before using it on important code.

## Does coo work on Linux, macOS and Windows?

CI runs the tests and guide checks on Ubuntu and macOS with the supported Python versions. Linux and macOS are the tested systems. WSL is not tested. Windows is not supported directly.

## Can I use it on a private repository?

Yes. coo uses your `gh` login, so it can reach whatever repositories that account can reach. Branch protection and the other gates work the same way. Your agent command may still send code to its model provider; check that provider's data terms first.

## Can I stop it in a hurry?

Touch the kill switch file `$HOME/.coo/state/disabled`. These tools then print `STANDING DOWN` and exit before changing anything: `coo-autofill`, `coo-pipeline`, `coo-ship`, `coo-review`, `coo-verdict`, `coo-mail`, `coo_launches.py` write commands (`launch`, `outcome`, `refuse`), `coo-labels --apply`, and `coo-clean`, `coo-reap`, `coo-tidy` with `--apply`. Tools not on that list do not check the switch; `coo-init`, `coo-check-post`, `coo-apply-guard` and `coo-lane-reference.sh` are examples and can still change files or GitHub. Read-only commands and dry runs still work. Remove the file to resume. To stop scheduled runs too, remove the timer lines as shown in [stop and pause](how-to/stop-and-pause.md). A running agent is not killed by the switch; stop it from your agent or terminal tool.

## Why did a merge stop even though CI was green?

coo also requires a ticket spec whose `allowed_files` cover the diff, a recorded review verdict at the exact head, and for tier C a security verdict. Find your message in [troubleshooting](troubleshooting.md) for the reason and the fix.

## Where do I report a bug or a security problem?

Open an issue for ordinary bugs. Do not put exploit details or secrets in a public issue. For security problems follow `SECURITY.md` and report privately.
