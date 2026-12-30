#!/usr/bin/env bash
# coo-tidy.sh [--apply]: delete LOCAL branches already merged into origin's default branch (git branch -d, merge-checked).
# Dry run by default. Skips any branch checked out in a worktree. Never touches remotes, dirty trees or unmerged work.
# Stands down under the kill switch when applying. Worktrees are handled by coo-reap.py, scratch and logs by coo-clean.py.
set -uo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
APPLY=0; [ "${1:-}" = "--apply" ] && APPLY=1
cfg() { python3 "$HERE/coo_config.py" get "$1"; }
ROOT=$(cfg site.repos_root) || exit 1; STATE=$(cfg site.state_dir) || exit 1
KS=$(cfg site.kill_switch) || { echo "cannot read kill_switch from config; failing closed"; exit 1; }
CAP=$(python3 "$HERE/coo_config.py" get tidy.max_branches_per_run 2>/dev/null) || CAP=50
if [ $APPLY = 1 ] && [ -e "$KS" ]; then echo "STANDING DOWN: kill switch present"; exit 7; fi
LOG="$STATE/logs/tidy.log"; del=0
[ $APPLY = 1 ] && mkdir -p "$STATE/logs"
for d in "$ROOT"/*/; do
  r=${d%/}; [ -e "$r/.git" ] || continue
  [ $APPLY = 1 ] && { git -C "$r" fetch -q origin 2>/dev/null; git -C "$r" worktree prune 2>/dev/null; }
  main=$(git -C "$r" symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##'); main=${main:-main}
  git -C "$r" rev-parse -q --verify "origin/$main" >/dev/null || continue
  co=$(git -C "$r" worktree list --porcelain | awk '/^branch /{sub("refs/heads/","",$2); print $2}')
  while IFS= read -r b; do
    [ -n "$b" ] || continue
    [ "$b" = "$main" ] && continue
    [ "$del" -ge "$CAP" ] && { echo "cap of $CAP deletions reached"; break; }
    grep -qxF -- "$b" <<<"$co" && continue
    if [ $APPLY = 0 ]; then echo "would delete $(basename "$r"):$b"; del=$((del+1))
    else git -C "$r" branch -d -- "$b" >/dev/null 2>&1 && { del=$((del+1)); echo "$(date '+%F %T') deleted $(basename "$r"):$b" >> "$LOG"; }; fi
  done < <(git -C "$r" branch --merged "origin/$main" --format='%(refname:short)')
done
if [ $APPLY = 1 ]; then echo "$(date '+%F %T') tidy done deleted=$del" | tee -a "$LOG"; else echo "dry run: pass --apply to delete"; fi
