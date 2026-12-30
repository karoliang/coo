#!/usr/bin/env python3
"""Print or apply coo's standard GitHub labels for one configured repository."""
import argparse
import shlex
import shutil
import subprocess
import sys

import coo_config


LABELS = (
    ("backlog", "ededed", "Work not yet ready for triage"),
    ("needs-triage", "d4c5f9", "Needs owner or CEO triage"),
    ("ready-for-author", "0e8a16", "Spec is ready for an author"),
    ("lane-claimed", "1d76db", "An author lane is working"),
    ("lane-failed", "b60205", "Author lane stopped without a pull request"),
    ("needs-spec", "d4c5f9", "Ticket needs a complete specification"),
    ("spec-proposed", "fbca04", "Proposed specification needs approval"),
    ("held", "cfd3d7", "Work is on hold"),
    ("blocked", "b60205", "Work is blocked"),
    ("owner", "5319e7", "Owner decision required"),
    ("security", "d93f0b", "Security review required"),
    ("tier-c", "5319e7", "Tier C security review required"),
)
TRUSTED_LABEL = ("coo-approved", "0e8a16", "Trusted for security checks")


def command(slug, label):
    name, color, description = label
    return ["gh", "label", "create", name, "--repo", slug, "--color", color,
            "--description", description, "--force"]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if not args.repo or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for c in args.repo):
        sys.exit("coo-labels: invalid repository name")
    try:
        cfg = coo_config.load()
        slug = coo_config.slug(cfg, args.repo)
        trusted_label = coo_config.opt(cfg, "security.trusted_label", "coo-approved")
    except (KeyError, OSError, ValueError) as exc:
        sys.exit(f"coo-labels: cannot read repository config: {exc}")
    labels = LABELS if any(label[0] == trusted_label for label in LABELS) else (*LABELS, (trusted_label, TRUSTED_LABEL[1], TRUSTED_LABEL[2]))
    if args.apply and coo_config.killed(cfg):
        sys.exit("coo-labels: STANDING DOWN, kill switch present")
    if not args.apply:
        for label in labels:
            print(shlex.join(command(slug, label)))
        return 0
    gh = shutil.which("gh")
    if not gh:
        sys.exit("coo-labels: cannot apply labels: gh is not installed or not on PATH")
    for label in labels:
        try:
            result = subprocess.run(command(slug, label), check=False, capture_output=True, text=True)
        except OSError as exc:
            sys.exit(f"coo-labels: cannot apply {label[0]}: {exc}")
        if result.returncode:
            sys.exit(f"coo-labels: gh failed for label {label[0]} (exit {result.returncode})")
    print(f"coo-labels: applied {len(labels)} labels to {slug}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
