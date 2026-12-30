# Contributing

Thanks for helping. The short version: open an issue first for anything bigger than a typo, keep changes small, show evidence.

## Setup

Python 3.11+, bash, git. No packages to install. Run the whole gate before you push:

```bash
tools/coo-check.sh
```

It needs no network, no `gh` and no model. It also runs `shellcheck` and `ruff` when they are installed, plus the repo lint
and (if installed) gitleaks. CI runs the same things.

For the offline live-loop harness using a temporary bare remote and fake `gh`, see [docs/smoke.md](docs/smoke.md).

## Changes

- Follow the ticket-is-the-spec idea: say which files you change, the command that proves it, and what it should print.
- Bisectable commits. `git add <files>`, never `git add -A`. Do not force-push a branch others use; merge main instead.
- Update `CHANGELOG.md` (one to three lines under Unreleased) and add or change tests next to the code.
- Gate code (`tier.py`, `coo-ship.sh`, `coo_ledger.py`, `coo-verdict.py`, `coo-allowed-files.py`, `coo-ci.py`, `.github/`) is
  tier C under our own rules: expect a closer review.
- Never commit real names of people, hosts, products or repos, home-directory paths, keys or tokens. `tools/coo-lint-repo.py`
  checks this against `.github/private-denylist.txt`. Maintainers keep real names in the gitignored
  `.github/private-denylist.local`.
- Markdown style: no em-dashes, absolute ISO dates, one concept per document.
- Sign off commits (`git commit -s`, the Developer Certificate of Origin).

## What to expect

First reply within 48 hours and a verdict within 7 days. Accepted work is credited by handle in the changelog. Pull requests
are reviewed as plain text; nothing from a pull request is run with secrets.
