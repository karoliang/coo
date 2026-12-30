# Security

coo starts coding agents with your credentials and lets them push branches. Treat a flaw in a gate as a security issue.

## Reporting

Use GitHub private vulnerability reporting on this repository: https://github.com/karoliang/coo/security/advisories/new.
If that is not available, open a public issue that says only "security contact requested", with no details, and a maintainer
will reply there. Please do not put exploit details or secrets in a public issue. First reply within 48 hours, verdict within
7 days.

## Scope

In scope: `tools/` (especially `coo-ship.sh`, `coo_ledger.py`, `coo-verdict.py`, `coo-allowed-files.py`, `coo-ci.py`,
`tier.py`), the cleaners (`coo-reap.py`, `coo-clean.py`, `coo-tidy.sh`), the skills, the CI workflows and the config defaults.
Out of scope: the agent runtime you plug in through `spawn_cmd` and `list_cmd`, GitHub itself, and third-party tools.

Examples of reportable issues: a way to merge without the head-sha, allowed_files, CI or verdict gates; a way to make a worker
review its own work; a stranger's issue text reaching a worker without a maintainer's label; a cleaner deleting a path outside
its roots or unpushed work; a secret reaching a prompt or log.

## Supported versions

Fixes land on `main`. Before 1.0 only the latest release is supported.

## Trust model, in short

- Automation acts only on issues written by an owner, member or collaborator, or labelled by a maintainer (`[security]` in the
  config). A label applied to a stranger's issue is trusted at that moment; re-read the body before labelling, because the
  author can edit it afterwards.
- The verdict ledger is a plain local file. Anyone who can write it can forge a verdict, so keep it mode 0600 and out of reach
  of worker sessions. Branch protection with required checks and review is the backstop and should stay on.
- No runtime dependencies: Python standard library, bash, git and `gh`.
