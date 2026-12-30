# Publish checklist

The owner and CTO complete this checklist before publishing. Publishing is
the owner's decision. Keep the repository private until every gate below is complete.

## Owner gate

- [ ] The owner approves the visibility change. No automation changes visibility,
  creates an account, publishes a package, creates a page, or publishes a post.
- [ ] The CTO confirms the technical gates below are complete before the owner
  changes visibility.
- [ ] Check the LICENSE copyright line and confirm SECURITY, CONTRIBUTING, and
  CODE_OF_CONDUCT contain the public versions wanted by the owner.

## CI workflow

- [ ] Restore `push` and `pull_request` triggers in `.github/workflows/ci.yml`.
- [ ] Widen the matrix to `ubuntu-latest` and `macos-latest`, and Python 3.11,
  3.12, 3.13, and 3.x.
- [ ] Remove the private-period workflow comment.
- [ ] Update or remove `tests/test_ci_workflow.py` so the widened workflow
  passes its tests.

## Public placeholders

- [ ] Replace `@your-org/maintainers` and the placeholder comment in
  `.github/CODEOWNERS` with the intended public owners.
- [ ] Replace the `your-org` security advisory URL in
  `.github/ISSUE_TEMPLATE/config.yml`.
- [ ] Update the `Status: ... unpublished draft` line in README.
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
