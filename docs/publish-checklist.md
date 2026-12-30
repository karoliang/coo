# Publish checklist

The repository is public. Use this checklist before any release or later change
to repository visibility. Publishing is the owner's decision.

## Owner gate

- [ ] The owner approves any visibility change. No automation changes visibility,
  creates an account, publishes a package, creates a page, or publishes a post.
- [ ] The CTO confirms the technical gates below are complete before the owner
  changes visibility.
- [ ] Check the LICENSE copyright line and confirm SECURITY, CONTRIBUTING, and
  CODE_OF_CONDUCT contain the public versions wanted by the owner.

## CI workflow

- [ ] `.github/workflows/ci.yml` runs on `push` and `pull_request` on Ubuntu and
  macOS with Python 3.11, 3.12, 3.13 and 3.x.
- [ ] `tests/test_ci_workflow.py` passes against that workflow.

## Public surface

- [ ] `python3 tools/coo-publish-check.py` passes: required public files exist,
  no placeholder orgs or URLs remain, and README status is current.
- [ ] Confirm `coo.example.toml` examples name no private organization, person,
  or product.

## Labels and GitHub settings

- [ ] Create the standard labels with
  `python3 tools/coo-labels.py --repo <name> --apply`, or run the printed
  `gh` commands, then verify the labels in the repository.
- [ ] Protect the base branch. Require CI checks, disallow force pushes, and
  disable admin bypass.
- [ ] Enable private vulnerability reporting and security advisories.
- [ ] Enable secret scanning and push protection when available.

## Final gate

- [ ] `python3 tools/coo-publish-check.py` exits 0.
- [ ] `bash tools/coo-check.sh` passes with Python 3.11 and 3.13, pinned ruff,
  and shellcheck.
- [ ] Gitleaks history and tree checks pass, and repository lint is clean.
- [ ] Review git history authors and confirm files and commits contain no
  private names or secrets.

## Release

- [ ] Set `VERSION` to the intended semver and add its CHANGELOG section.
- [ ] The owner decides whether to create a release or tag.
