#!/usr/bin/env bash
# coo-ship.sh [--dry-run] REPO PR HEAD40 "note"   : verify, apply every gate, merge, log.
# Never uses admin override, never force-pushes. Gates enforced on EVERY merge (no mode skips them):
#   1 exact head sha   2 ticket spec exists, the diff is non-empty and inside allowed_files, and required checks are green
#   3 required CI green
#   4 a recorded review verdict at that exact head by a reviewer other than the recorded author (every tier, A included)
#   5 tier C only: additionally a recorded security verdict from lanes.security_lanes, same independence rule
# A missing ticket spec or an empty diff refuses. The note is free text for the log; it unlocks nothing.
# Env: COO_SEAT=1   a CEO seat merges tier A/B only (config merge.seat_merge must be true; gate-loosening paths refused).
#      COO_ALLOW_EXTRA=1  overrides ONLY the "files outside allowed_files" refusal; the note must start with "ALLOW_EXTRA:"
#                         and the override is logged. It never overrides a missing spec, an empty diff or missing/failing checks.
set -uo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DRY=0; [ "${1:-}" = "--dry-run" ] && { DRY=1; shift; }
R=${1:?repo}; N=${2:?pr}; H=${3:?head sha}; NOTE=${4:-}
cfg() { python3 "$HERE/coo_config.py" get "$1"; }
ORG=$(cfg site.org) || exit 1; METHOD=$(cfg merge.method); LOG=$(cfg site.decisions_log)
SECLANES=$(python3 "$HERE/coo_config.py" get lanes.security_lanes 2>/dev/null | tr ' ' ',')
REPO_GLOBS=$(PYTHONPATH="$HERE" python3 - "$ORG/$R" <<'PY'
import json, sys
import coo_config
cfg = coo_config.load()
globs = coo_config.opt(cfg, "tier.repo_globs", {})
if not isinstance(globs, dict):
    sys.stderr.write("coo-ship: tier.repo_globs must be a table\n")
    sys.exit(1)
for repo, patterns in globs.items():
    if not isinstance(patterns, list) or not all(isinstance(pattern, str) for pattern in patterns):
        sys.stderr.write(f"coo-ship: tier.repo_globs.{repo} must be a list of strings\n")
        sys.exit(1)
print(json.dumps(globs.get(sys.argv[1], [])))
PY
) || exit 1
LOOSE_RE=$(cfg gates.loosening_regex); SEAT_OK=$(cfg merge.seat_merge); SEATLANES=$(cfg lanes.seat_review_lanes | tr ' ' ',')
case "$R" in *[!A-Za-z0-9._-]*|"") echo "bad repo name"; exit 1;; esac
case "$N" in *[!0-9]*|"") echo "bad PR number"; exit 1;; esac
case "$H" in *[!0-9a-f]*) echo "head must be 40 lowercase hex"; exit 1;; esac
[ ${#H} = 40 ] || { echo "head must be 40 lowercase hex"; exit 1; }
case "$METHOD" in squash|merge|rebase) ;; *) echo "bad merge.method $METHOD"; exit 1;; esac
KS=$(cfg site.kill_switch) || { echo "cannot read kill_switch from config; failing closed"; exit 1; }
BASE=$(python3 "$HERE/coo_config.py" get merge.base_branch 2>/dev/null) || BASE=main
if [ "$DRY" = 0 ] && [ -e "$KS" ]; then echo "STANDING DOWN: kill switch present"; exit 7; fi
if [ $DRY = 1 ]; then
  echo "dry-run: would verify head $H of $ORG/$R#$N, require a ticket spec, check allowed_files, require CI green,"
  echo "         require a review verdict at the head by a non-author (tier C: plus a security verdict),"
  echo "         merge via '$METHOD' with sha match, append to $LOG"; exit 0
fi
PRJ=$(gh api "repos/$ORG/$R/pulls/$N") || { echo "cannot read PR"; exit 1; }
CUR=$(echo "$PRJ" | python3 -c 'import json,sys; print(json.load(sys.stdin)["head"]["sha"])')
REF=$(echo "$PRJ" | python3 -c 'import json,sys; print(json.load(sys.stdin)["head"]["ref"])')
[ "$CUR" = "$H" ] || { echo "HEAD MOVED: now $CUR"; exit 1; }
PRBASE=$(echo "$PRJ" | python3 -c 'import json,sys; print(json.load(sys.stdin)["base"]["ref"])')
PRHEADREPO=$(echo "$PRJ" | python3 -c 'import json,sys; print((json.load(sys.stdin)["head"].get("repo") or {}).get("full_name",""))')
[ "$PRBASE" = "$BASE" ] || { echo "REFUSED: PR base is $PRBASE, configured base is $BASE"; exit 1; }
[ "$(echo "$PRHEADREPO" | tr '[:upper:]' '[:lower:]')" = "$(echo "$ORG/$R" | tr '[:upper:]' '[:lower:]')" ] || { echo "REFUSED: head repo '$PRHEADREPO' is not $ORG/$R (fork or deleted)"; exit 1; }
PRODUCT_ROOT=$(cfg site.repos_root) || { echo "cannot read product clone root"; exit 1; }
PRODUCT_ROOT="$PRODUCT_ROOT/$R"
TMP_WT=""
cleanup_update_worktree() {
  if [ -n "$TMP_WT" ] && [ -d "$TMP_WT" ] && [ -d "$PRODUCT_ROOT/.git" ]; then
    git -C "$PRODUCT_ROOT" worktree remove --force "$TMP_WT" >/dev/null 2>&1 || true
  fi
}
trap cleanup_update_worktree EXIT
update_round=0
while :; do
  PRSTATE=$(gh pr view "$N" -R "$ORG/$R" --json headRefOid,mergeStateStatus,mergeable,baseRefOid,headRefName) || { echo "cannot read PR merge state"; exit 1; }
  STATE_HEAD=$(echo "$PRSTATE" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("headRefOid", ""))')
  MERGE_STATE=$(echo "$PRSTATE" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("mergeStateStatus", ""))')
  MERGEABLE=$(echo "$PRSTATE" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("mergeable", ""))')
  PR_REF=$(echo "$PRSTATE" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("headRefName", ""))')
  [ -n "$STATE_HEAD" ] || STATE_HEAD=$H
  [ -n "$PR_REF" ] || PR_REF=$REF
  [ "$STATE_HEAD" = "$H" ] || { echo "HEAD MOVED: now $STATE_HEAD"; exit 1; }
  if [ "$MERGE_STATE" = "DIRTY" ] || [ "$MERGEABLE" = "CONFLICTING" ]; then
    echo "STOPPED: PR #$N conflicts with main; merge main into $PR_REF, resolve conflicts, push, and rerun coo-ship"; exit 1
  fi
  [ "$MERGE_STATE" = "BEHIND" ] || break
  if [ "$update_round" -ge 3 ]; then echo "PR #$N is still behind main after 3 update rounds; not merged"; exit 1; fi
  [ -d "$PRODUCT_ROOT/.git" ] || { echo "STOPPED: product clone not found at $PRODUCT_ROOT"; exit 1; }
  UPDATE_FILES=$(gh api "repos/$ORG/$R/pulls/$N/files" --paginate --jq '.[].filename') || { echo "STOPPED: could not read changed files for PR #$N"; exit 1; }
  UPDATE_TIER=$(printf '%s\n' "$UPDATE_FILES" | python3 "$HERE/tier.py" --repo-globs-json "$REPO_GLOBS") || { echo "STOPPED: could not read changed files for PR #$N"; exit 1; }
  UPDATE_TIER=${UPDATE_TIER%%$'\n'*}
  [ -n "$UPDATE_TIER" ] || { echo "STOPPED: could not read changed files for PR #$N"; exit 1; }
  echo "PR #$N is behind main; merging main into $PR_REF and updating the branch"
  OLD=$H
  git -C "$PRODUCT_ROOT" fetch origin "$BASE:refs/remotes/origin/$BASE" "$PR_REF:refs/remotes/origin/pull/$N/head" >/dev/null 2>&1 || { echo "STOPPED: could not fetch main and PR #$N"; exit 1; }
  PR_HEAD_REF="refs/remotes/origin/pull/$N/head"
  FETCHED=$(git -C "$PRODUCT_ROOT" rev-parse "$PR_HEAD_REF" 2>/dev/null) || { echo "STOPPED: could not resolve PR #$N head"; exit 1; }
  [ "$FETCHED" = "$OLD" ] || { echo "HEAD MOVED: fetched PR head is $FETCHED"; exit 1; }
  TMP_WT="$PRODUCT_ROOT/.worktrees/coo-ship-update-$N-$$"
  mkdir -p "$(dirname "$TMP_WT")"
  if ! git -C "$PRODUCT_ROOT" worktree add --detach "$TMP_WT" "$OLD" >/dev/null 2>&1; then echo "STOPPED: could not create update worktree for PR #$N"; exit 1; fi
  if ! git -C "$TMP_WT" merge --no-edit "origin/$BASE" >/dev/null 2>&1; then
    git -C "$TMP_WT" merge --abort >/dev/null 2>&1 || true
    git -C "$PRODUCT_ROOT" worktree remove --force "$TMP_WT" >/dev/null 2>&1 || true
    echo "STOPPED: PR #$N conflicts with main; merge main into $PR_REF, resolve conflicts, push, and rerun coo-ship"; exit 1
  fi
  NEW=$(git -C "$TMP_WT" rev-parse HEAD) || { git -C "$PRODUCT_ROOT" worktree remove --force "$TMP_WT" >/dev/null 2>&1 || true; echo "STOPPED: could not resolve updated head for PR #$N"; exit 1; }
  if ! git -C "$TMP_WT" push origin "HEAD:refs/heads/$PR_REF" >/dev/null 2>&1; then
    git -C "$PRODUCT_ROOT" worktree remove --force "$TMP_WT" >/dev/null 2>&1 || true
    echo "STOPPED: push of updated PR #$N branch was rejected; no merge attempted"; exit 1
  fi
  git -C "$PRODUCT_ROOT" worktree remove "$TMP_WT" >/dev/null 2>&1 || { echo "STOPPED: could not remove temporary update worktree for PR #$N"; exit 1; }
  H=$NEW
  if ! python3 "$HERE/coo-check-post.py" "$R" "$NEW"; then echo "STOPPED: coo-check failed at updated PR #$N head $NEW"; exit 1; fi
  MAINBASE=$(git -C "$PRODUCT_ROOT" merge-base "$OLD" "origin/$BASE" 2>/dev/null) || { echo "STOPPED: could not compare PR #$N files with main"; exit 1; }
  MAIN_FILES=$(git -C "$PRODUCT_ROOT" diff --name-only "$MAINBASE" "origin/$BASE") || { echo "STOPPED: could not compare PR #$N files with main"; exit 1; }
  CARRY_OK=1
  while IFS= read -r file; do
    [ -n "$file" ] || continue
    if grep -Fx "$file" >/dev/null <<<"$UPDATE_FILES"; then CARRY_OK=0; break; fi
  done <<EOF_MAIN_FILES
$MAIN_FILES
EOF_MAIN_FILES
  TIER=$UPDATE_TIER
  CARRY_KINDS=review; [ "$TIER" = "C" ] && CARRY_KINDS=review,security
  if [ "$CARRY_OK" = 1 ]; then
    for kind in $(echo "$CARRY_KINDS" | tr ',' ' '); do
      python3 "$HERE/coo-verdict.py" carry --repo "$R" --pr "$N" --from-head "$OLD" --to-head "$NEW" --kind "$kind" || { echo "STOPPED: could not carry $kind verdict to updated PR #$N head $NEW"; exit 1; }
    done
  else
    echo "PR #$N files changed on main; running a new review at $NEW"
    if ! python3 "$HERE/coo-review.py" "$R" "$N"; then echo "STOPPED: new review failed at PR #$N head $NEW"; exit 1; fi
    if [ "$TIER" = "C" ]; then
      python3 "$HERE/coo-verdict.py" check --repo "$R" --head "$NEW" --ref "$PR_REF" --kinds security --seclanes "$SECLANES" --pr "$N" >/dev/null 2>&1 || { echo "STOPPED: new security verdict needed at PR #$N head $NEW"; exit 4; }
    fi
  fi
  update_round=$((update_round + 1))
done
H=$STATE_HEAD
FILES=$(gh api "repos/$ORG/$R/pulls/$N/files" --paginate --jq '.[].filename')
TIER=$(printf '%s\n' "$FILES" | python3 "$HERE/tier.py" --repo-globs-json "$REPO_GLOBS") || { echo "STOPPED: could not read changed files for PR #$N"; exit 1; }
TIER=${TIER%%$'\n'*}
[ -n "$TIER" ] || { echo "STOPPED: could not read changed files for PR #$N"; exit 1; }
AF=$(python3 "$HERE/coo-allowed-files.py" --finished-job "$R" "$N" 2>&1); AFRC=$?; echo "$AF" | tail -1
if [ $AFRC = 3 ]; then echo "REFUSED: no ticket spec to verify the diff against"; exit 5; fi
if [ $AFRC = 4 ]; then echo "REFUSED: the PR has no changed files (empty diff)"; exit 5; fi
if [ $AFRC = 5 ]; then
  case "$NOTE" in ALLOW_EXTRA:*) [ -n "${COO_ALLOW_EXTRA:-}" ] || { echo "REFUSED: files outside the ticket's allowed_files"; exit 5; }
    echo "WARNING: allowed_files override in use: $NOTE" >&2;;
  *) echo "REFUSED: files outside the ticket's allowed_files"; exit 5;; esac
elif [ $AFRC = 6 ]; then echo "REFUSED: required CI is not green"; exit 6
elif [ $AFRC != 0 ]; then echo "REFUSED: allowed_files check failed (rc $AFRC)"; exit 5; fi
python3 "$HERE/coo-ci.py" "$R" "$N" || { echo "REFUSED: required CI is not green"; exit 6; }
KINDS=review; LANES=""
if [ "$TIER" = "C" ]; then
  KINDS=review,security
  [ -n "$SECLANES" ] || { echo "REFUSED: tier C needs lanes.security_lanes set in config (no security lane configured)"; exit 4; }
fi
if [ -n "${COO_SEAT:-}" ]; then
  [ "$SEAT_OK" = "True" ] || [ "$SEAT_OK" = "true" ] || { echo "REFUSED (seat): merge.seat_merge is off in config"; exit 6; }
  { [ "$TIER" = "A" ] || [ "$TIER" = "B" ]; } || { echo "REFUSED (seat): tier $TIER is CTO-stamped; file for-stamp"; exit 6; }
  L=$(echo "$FILES" | grep -E -i "$LOOSE_RE" | head -5 | tr '\n' ' ')
  [ -z "$L" ] || { echo "REFUSED (seat): gate-related paths need the CTO countersign: $L"; exit 6; }
  [ "$TIER" = "B" ] && LANES="$SEATLANES"
fi
python3 "$HERE/coo-verdict.py" check --repo "$R" --head "$H" --ref "$REF" --kinds "$KINDS" --lanes "$LANES" --seclanes "$SECLANES" --pr "$N" \
  || { echo "REFUSED: verdict gate failed for tier $TIER"; exit 4; }
[ -n "${COO_SEAT:-}" ] && NOTE="seat-merge (gates: tier $TIER, allowed_files, CI, verdicts at head): $NOTE"
if OUT=$(gh api -X PUT "repos/$ORG/$R/pulls/$N/merge" -f sha="$H" -f merge_method="$METHOD" --jq '.merged,.sha' 2>&1); then
  echo "merged $R#$N $OUT"
else
  echo "merge failed: $OUT"; exit 2
fi
mkdir -p "$(dirname "$LOG")"; echo "$(date +%F) $R $N merged ${H:0:8} (tier $TIER; $NOTE)" >> "$LOG"
fast_forward_product_clone() {
  local root branch dirty worktree_dir resolved_dir valid_worktree_dir
  root=$(cfg site.repos_root) || { echo "note: could not read product clone root; skipped fast-forward"; return; }
  root="$root/$R"
  [ -d "$root/.git" ] || { echo "note: product clone $root is unavailable; skipped fast-forward"; return; }
  root=$(cd "$root" 2>/dev/null && pwd -P) || { echo "note: product clone $root is unavailable; skipped fast-forward"; return; }
  if ! git -C "$root" fetch origin >/dev/null 2>&1; then
    echo "note: could not fetch origin in product clone $root; skipped fast-forward"
    return
  fi
  branch=$(git -C "$root" symbolic-ref --quiet --short HEAD 2>/dev/null) || {
    echo "note: product clone $root is detached; skipped fast-forward"
    return
  }
  if [ "$branch" != "$BASE" ]; then
    echo "note: product clone $root is on $branch, not $BASE; skipped fast-forward"
    return
  fi
  worktree_dir=$(PYTHONPATH="$HERE" python3 -c 'import coo_config; print(coo_config.opt(coo_config.load(), "tidy.worktree_dir", ".worktrees"))' 2>/dev/null) || worktree_dir=
  valid_worktree_dir=1
  case "$worktree_dir" in
    ""|/*|..|../*|*/..|*/../*) valid_worktree_dir=0 ;;
  esac
  if [ "$valid_worktree_dir" -eq 1 ]; then
    resolved_dir=$(cd "$root" && python3 -c 'import os,sys; print(os.path.realpath(os.path.join(sys.argv[1], sys.argv[2])))' "$root" "$worktree_dir" 2>/dev/null) || valid_worktree_dir=0
    case "$resolved_dir" in
      "$root"/*) ;;
      *) valid_worktree_dir=0 ;;
    esac
  fi
  if [ "$valid_worktree_dir" -ne 1 ]; then
    dirty=unavailable
  else
    dirty=$(git -C "$root" status --porcelain --untracked-files=all -- . ":(exclude)$worktree_dir" ":(exclude)$worktree_dir/**" 2>/dev/null) || dirty=unavailable
  fi
  if [ -n "$dirty" ]; then
    echo "note: product clone $root is dirty; skipped fast-forward"
    return
  fi
  if ! git -C "$root" merge --ff-only "origin/$BASE" >/dev/null 2>&1; then
    echo "note: could not fast-forward product clone $root to origin/$BASE"
  fi
}
cleanup_merged_worktrees() {
  local root repos_root worktree_dir worktree head branch status worktree_real
  repos_root=$(cfg site.repos_root) || { echo "note: cannot read product clone root; skipped worktree cleanup"; return; }
  root="$repos_root/$R"
  [ -d "$root/.git" ] || { echo "note: product clone $root not found; nothing to clean"; return; }
  root=$(cd "$root" 2>/dev/null && pwd -P) || { echo "warning: cannot resolve repo clone; skipped worktree cleanup" >&2; return; }
  worktree_dir=$(PYTHONPATH="$HERE" python3 -c 'import coo_config; print(coo_config.opt(coo_config.load(), "tidy.worktree_dir", ".worktrees"))' 2>/dev/null) || { echo "warning: cannot read worktree_dir; skipped worktree cleanup" >&2; return; }
  case "$worktree_dir" in
    /*|..|../*|*/..|*/../*) echo "warning: invalid tidy.worktree_dir; skipped worktree cleanup" >&2; return ;;
  esac
  worktree_dir=$(cd "$root/$worktree_dir" 2>/dev/null && pwd -P) || { echo "note: worktree directory not found; nothing to clean"; return; }
  case "$worktree_dir" in
    "$root"/*) ;;
    *) echo "warning: tidy.worktree_dir resolves outside repo clone; skipped worktree cleanup" >&2; return ;;
  esac
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      "worktree "*) worktree=${line#worktree } ;;
      "HEAD "*) head=${line#HEAD } ;;
      "branch "*) branch=${line#branch } ;;
      "")
        case "${worktree:-}" in
          "$worktree_dir"/*)
            worktree_real=$(cd "$worktree" 2>/dev/null && pwd -P) || { worktree=; head=; continue; }
            case "$worktree_real" in
              "$root"/*)
                case "$worktree_real" in
                  "$worktree_dir"/*)
                    if [ "$head" != "$H" ] && [ "${branch:-}" != "refs/heads/$REF" ]; then
                      echo "note: kept worktree $worktree_real (HEAD differs from merged PR)"
                    else
                      status=$(git -C "$worktree_real" status --porcelain 2>/dev/null) || status=unavailable
                      if [ -n "$status" ]; then
                        echo "note: kept worktree $worktree_real (working tree is dirty)"
                      elif ! git -C "$root" worktree remove "$worktree_real"; then
                        echo "warning: could not remove clean merged worktree $worktree_real" >&2
                      fi
                    fi
                    ;;
                esac
                ;;
            esac
            ;;
        esac
        worktree=; head=; branch= ;;
    esac
  done < <(git -C "$root" worktree list --porcelain)
}
cleanup_merged_worktrees
fast_forward_product_clone
