# coo

coo is a small ticket-to-merge workflow for coding agents on GitHub. It takes an issue as the spec, has a worker make the change, runs checks and an independent review, and merges only when every gate passes.

For: developers and small teams who already use GitHub and a coding-agent command. Not for: anyone looking for a hosted service, a built-in model, a graphical app, or a full platform. coo runs local scripts and uses your own GitHub login and agent command.

```mermaid
flowchart LR
  T[Ticket] --> A[Author]
  A --> C[Checks]
  C --> R[Review]
  R --> M[Merge]
```

## Try it

The demo needs Python 3.11 or newer as `python3` on your `PATH`.

```bash
git clone https://github.com/karoliang/coo.git
cd coo
python3 tools/coo-demo.py
```

The demo runs the whole loop offline in a throwaway folder with a fake GitHub and a pretend worker. It needs no account, network, model or cost. Run `python3 tools/coo-demo.py --bad-change` to see a bad change refused.

## Set it up

Follow [getting started](docs/getting-started.md) to connect GitHub, a practice repository and an agent command, then merge your first ticket. Every setting is in the [setup reference](docs/setup.md). To understand the moving parts first, read [how coo works](docs/how-coo-works.md). For all pages in one place, see the [documentation index](docs/README.md).

## How do I ...

- ... find a page? [Documentation index](docs/README.md)
- ... set up coo from nothing? [Getting started](docs/getting-started.md)
- ... check an existing setup? [Setup reference](docs/setup.md) and `python3 tools/coo-doctor.py`
- ... see the whole loop and safety rules? [How coo works](docs/how-coo-works.md)
- ... connect an agent program? [Connect an agent program](docs/how-to/connect-an-agent.md) and [any other program](docs/how-to/other-agent.md)
- ... write a good ticket? [Write a good ticket](docs/how-to/write-a-ticket.md)
- ... add another repository? [Add another repository](docs/how-to/add-a-repository.md)
- ... run coo by itself? [Run coo by itself](docs/how-to/run-by-itself.md)
- ... stop or pause everything? [Stop and pause everything](docs/how-to/stop-and-pause.md)
- ... fix a failed review or a red check? [Fix a failed review or a red check](docs/how-to/fix-failed-review-or-check.md)
- ... choose review tiers? [Choose a tier](docs/how-to/choose-tiers.md) and [Review tiers](docs/review-tiers.md)
- ... set limits and keep costs down? [Set limits and keep costs down](docs/how-to/limits-and-costs.md)
- ... understand seats and skills? [Seats and skills](docs/how-to/seats-and-skills.md)
- ... update coo? [Update coo](docs/how-to/update-coo.md)
- ... remove coo completely? [Remove coo completely](docs/how-to/remove-coo.md)
- ... understand the lane contract? [Lanes](docs/lanes.md)
- ... understand the four steps? [The four-step loop](docs/four-step.md)
- ... run the offline live-loop harness? [Smoke guide](docs/smoke.md)
- ... clean worktrees and logs? [Tidy](docs/tidy.md)
- ... send mail between seats? [Mailbox](docs/mailbox.md)
- ... see launch outcomes? [Launch ledger](docs/launch-ledger.md)
- ... guard a migration? [Apply guard](docs/apply-guard.md)
- ... understand a stop message? [Troubleshooting](docs/troubleshooting.md)
- ... look up a word? [Words explained](docs/words.md)
- ... ask about safety, cost or rights? [FAQ](docs/faq.md)

## Help

- Questions and bug reports: [open an issue](https://github.com/karoliang/coo/issues).
- Security problems: follow [SECURITY.md](SECURITY.md) and report privately. Do not put exploit details or secrets in a public issue.
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md).
- Changes: [CHANGELOG.md](CHANGELOG.md).
- License: MIT, see [LICENSE](LICENSE).
