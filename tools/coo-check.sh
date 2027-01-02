#!/usr/bin/env bash
# coo-check.sh: the single self-check. Needs no network, no gh, no model. Exit 0 = healthy.
# Syntax-checks every tool, runs the unit tests, the offline smoke harness and the repo lint, exercises each loop in --dry-run on a fixture, and runs
# the linters shellcheck and ruff, and gitleaks, when they are installed (CI installs all three).
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd) || exit 1
cd "$ROOT" || exit 1
fail=0
have() { command -v "$1" >/dev/null 2>&1; }
if ! have python3; then echo "coo-check: Python 3.11 or newer is required; python3 not found"; exit 1; fi
if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
  version=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo "unknown")
  echo "coo-check: Python 3.11 or newer is required; found $version"
  exit 1
fi
TMP=$(mktemp -d)
step_pid=""
step_label="setup"
# shellcheck disable=SC2329  # called from the signal traps below
on_stop() {
  if [ -n "$step_pid" ]; then kill "$step_pid" 2>/dev/null; step_pid=""; fi
  echo "coo-check: stopped during $step_label"
  exit "$1"
}
trap 'rm -rf "$TMP"' EXIT
trap 'on_stop 130' INT
trap 'on_stop 143' TERM
# step LABEL CMD...: run once, keep output quiet on success, print all of it on failure.
step() {
  local label=$1; shift
  step_label=$label
  "$@" >"$TMP/step.out" 2>&1 &
  step_pid=$!
  wait "$step_pid"; local rc=$?
  step_pid=""
  if [ "$rc" = 0 ]; then echo "ok   $label"; else echo "FAIL $label"; cat "$TMP/step.out"; fail=1; fi
}
for f in tools/*.sh; do step "bash -n $f" bash -n "$f"; done
for f in tools/*.py; do step "parse $f" python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$f"; done
echo "run  unit tests (quiet while they run; usually one to two minutes)"
step "unit tests" python3 -W ignore -m unittest discover -s tests -q
step "smoke" python3 tests/smoke/smoke.py
step "repo lint" python3 tools/coo-lint-repo.py
if have shellcheck; then step shellcheck shellcheck tools/*.sh; else echo "skip shellcheck (not installed)"; fi
if have ruff; then step ruff ruff check tools tests; else echo "skip ruff (not installed)"; fi
if have gitleaks; then
  step "gitleaks history" gitleaks detect --source . --config .gitleaks.toml --redact --no-banner
  step "gitleaks tree" gitleaks detect --source . --config .gitleaks.toml --no-git --redact --no-banner
else echo "skip gitleaks (not installed)"; fi
sed "s#\\\$HOME/\\.coo#$TMP#g" coo.example.toml > "$TMP/coo.toml"
export COO_CONFIG="$TMP/coo.toml"
step "autofill dry-run" python3 tools/coo-autofill.py --repo product-a --dry-run --fixture tests/fixture.json
step "pipeline dry-run" python3 tools/coo-pipeline.py --repo product-a --dry-run --fixture tests/fixture.json
step "ship dry-run" bash tools/coo-ship.sh --dry-run product-a 1 0000000000000000000000000000000000000000 "check"
step "tidy dry-run" bash tools/coo-tidy.sh
step "reap dry-run" python3 tools/coo-reap.py --ctx tests/fixture-ctx.json
step "clean dry-run" python3 tools/coo-clean.py --ctx tests/fixture-ctx.json all
if [ "$fail" = 0 ]; then echo "coo-check: all good"; else echo "coo-check: FAILED"; fi
exit "$fail"
