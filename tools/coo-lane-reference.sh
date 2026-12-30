#!/usr/bin/env bash
# Small reference worker launcher for coo. The configured lane command is a
# shell command string and runs in a detached, non-interactive bash process.
set -u

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
CONFIG_TOOL="$SCRIPT_DIR/coo_config.py"

usage() {
  printf 'usage: %s spawn <lane> <repo> <tag> <prompt-file> | list\n' "$0" >&2
}

get_config() {
  python3 "$CONFIG_TOOL" get "$1" 2>/dev/null
}

valid_piece() {
  case "$1" in
    ''|*[!A-Za-z0-9._-]*) return 1 ;;
    *) return 0 ;;
  esac
}

live_worker_for_repo_tag() {
  local wanted_repo wanted_tag workers_dir entry pid title worker_repo worker_tag
  wanted_repo=$1
  wanted_tag=$2
  workers_dir=$(get_config site.state_dir) || return 1
  workers_dir="$workers_dir/lane-workers"
  [ -d "$workers_dir" ] || return 1
  for entry in "$workers_dir"/*; do
    [ -f "$entry" ] || continue
    IFS=' ' read -r pid title < "$entry" || true
    case "$pid" in ''|*[!0-9]*) rm -f "$entry"; continue ;; esac
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$entry"
      continue
    fi
    IFS=' ' read -r _ worker_repo worker_tag <<EOF
$title
EOF
    if [ "$worker_repo" = "$wanted_repo" ] && [ "$worker_tag" = "$wanted_tag" ]; then
      return 0
    fi
  done
  return 1
}

registered_worktree_matches() {
  local wanted_path listed_path listed_branch line
  wanted_path=$1
  listed_path=
  listed_branch=
  while IFS= read -r line; do
    case "$line" in
      "worktree "*) listed_path=${line#worktree } ;;
      "branch "*) listed_branch=${line#branch } ;;
      "")
        if [ "$listed_path" = "$wanted_path" ] && [ "$listed_branch" = "refs/heads/$branch" ]; then
          return 0
        fi
        listed_path=
        listed_branch=
        ;;
    esac
  done <<< "$2"
  [ "$listed_path" = "$wanted_path" ] && [ "$listed_branch" = "refs/heads/$branch" ]
}

list_workers() {
  workers_dir=$(get_config site.state_dir) || return 0
  workers_dir="$workers_dir/lane-workers"
  [ -d "$workers_dir" ] || return 0
  for entry in "$workers_dir"/*; do
    [ -f "$entry" ] || continue
    IFS=' ' read -r pid title < "$entry" || true
    case "$pid" in ''|*[!0-9]*) rm -f "$entry"; continue ;; esac
    if kill -0 "$pid" 2>/dev/null; then
      printf '%s\n' "$title"
    else
      rm -f "$entry"
    fi
  done
}

if [ "$#" -eq 1 ] && [ "$1" = list ]; then
  list_workers
  exit 0
fi

if [ "$#" -ne 5 ] || [ "$1" != spawn ]; then
  usage
  exit 2
fi

lane=$2
repo=$3
tag=$4
prompt=$5
if ! valid_piece "$lane" || ! valid_piece "$repo" || ! valid_piece "$tag" || [ "$lane" = . ] || [ "$lane" = .. ] || [ "$repo" = . ] || [ "$repo" = .. ] || [ "$tag" = . ] || [ "$tag" = .. ]; then
  printf 'coo-lane-reference: lane, repo, and tag must use letters, digits, dot, underscore, or hyphen, and cannot be . or ..\n' >&2
  exit 2
fi
if [ ! -f "$prompt" ] || [ ! -r "$prompt" ]; then
  printf 'coo-lane-reference: prompt file is missing or unreadable: %s\n' "$prompt" >&2
  exit 2
fi

org=$(get_config site.org) || { printf 'coo-lane-reference: site.org unavailable\n' >&2; exit 2; }
repos_root=$(get_config site.repos_root) || { printf 'coo-lane-reference: site.repos_root unavailable\n' >&2; exit 2; }
state_dir=$(get_config site.state_dir) || { printf 'coo-lane-reference: site.state_dir unavailable\n' >&2; exit 2; }
agent_cmd=$(get_config "lanes.commands.$lane") || { printf 'coo-lane-reference: lane command unavailable: %s\n' "$lane" >&2; exit 2; }
if [ -z "$org" ] || ! valid_piece "$org" || [ -z "$agent_cmd" ]; then
  printf 'coo-lane-reference: invalid or missing lane configuration\n' >&2
  exit 2
fi
agent_name=$(printf '%s\n' "$agent_cmd" | awk '{print $1}')
if [ -z "$agent_name" ] || ! command -v "$agent_name" >/dev/null 2>&1; then
  printf 'coo-lane-reference: configured agent command is unavailable: %s\n' "$agent_name" >&2
  exit 2
fi

repo_dir="$repos_root/$repo"
worktree="$repo_dir/.worktrees/$tag-$lane"
branch="$org/$tag"
out="$state_dir/$repo/work/$tag-$lane.out"
workers_dir="$state_dir/lane-workers"
title="$lane $repo $tag"

if [ ! -d "$repo_dir/.git" ] && [ ! -f "$repo_dir/.git" ]; then
  printf 'coo-lane-reference: repository clone missing: %s\n' "$repo_dir" >&2
  exit 2
fi
author_lane=$(get_config lanes.author_lane 2>/dev/null || true)
author_lane_big=$(get_config lanes.author_lane_big 2>/dev/null || true)
if [ "$lane" = "$author_lane" ] || [ "$lane" = "$author_lane_big" ]; then
  local_email=$(git -C "$repo_dir" config --local --get user.email 2>/dev/null || true)
  identity_ok=0
  if [ -n "$local_email" ]; then
    allowed_authors="$repo_dir/.github/allowed-authors.txt"
    if [ ! -f "$allowed_authors" ]; then
      identity_ok=1
    elif python3 -c 'import fnmatch, sys; email, path = sys.argv[1:]; patterns = (line.strip() for line in open(path, encoding="utf-8")); print(int(any(p and not p.startswith("#") and fnmatch.fnmatchcase(email, p) for p in patterns)))' "$local_email" "$allowed_authors" 2>/dev/null | grep -qx 1; then
      identity_ok=1
    fi
  fi
  if [ "$identity_ok" -ne 1 ]; then
    printf 'coo-lane-reference: author spawn requires a local allowed git identity; type git -C "%s" config user.name "Your Name" and git -C "%s" config user.email "noreply@users.noreply.github.com".\n' "$repo_dir" "$repo_dir" >&2
    exit 2
  fi
fi
reuse_worktree=0
if [ -e "$worktree" ] || [ -L "$worktree" ]; then
  if [ -L "$worktree" ]; then
    printf 'coo-lane-reference: existing worktree path is a symlink: %s\n' "$worktree" >&2
    exit 4
  fi
  canonical_worktree=$(cd -P -- "$worktree" 2>/dev/null && pwd -P) || {
    printf 'coo-lane-reference: cannot resolve existing worktree path: %s\n' "$worktree" >&2
    exit 4
  }
  worktree_list=$(git -C "$repo_dir" worktree list --porcelain 2>/dev/null) || {
    printf 'coo-lane-reference: cannot verify existing worktree registration: %s\n' "$worktree" >&2
    exit 4
  }
  if ! registered_worktree_matches "$canonical_worktree" "$worktree_list"; then
    printf 'coo-lane-reference: existing path is not a registered worktree on branch refs/heads/%s: %s\n' "$branch" "$worktree" >&2
    exit 4
  fi
  current_branch=$(git -C "$worktree" branch --show-current 2>/dev/null || true)
  if [ "$current_branch" != "$branch" ]; then
    printf 'coo-lane-reference: existing worktree is on branch %s, expected %s: %s\n' "${current_branch:-unknown}" "$branch" "$worktree" >&2
    exit 4
  fi
  if [ -n "$(git -C "$worktree" status --porcelain 2>/dev/null)" ]; then
    printf 'coo-lane-reference: existing worktree is dirty: %s\n' "$worktree" >&2
    exit 4
  fi
  if live_worker_for_repo_tag "$repo" "$tag"; then
    printf 'coo-lane-reference: existing worktree is held by a live worker for %s %s: %s\n' "$repo" "$tag" "$worktree" >&2
    exit 4
  fi
  reuse_worktree=1
else
  if git -C "$repo_dir" worktree list --porcelain | grep -Fqx "branch refs/heads/$branch"; then
    printf 'coo-lane-reference: branch is already checked out elsewhere: %s\n' "$branch" >&2
    exit 4
  fi
  if git -C "$repo_dir" show-ref --verify --quiet "refs/heads/$branch"; then
    printf 'coo-lane-reference: branch already exists without a reusable worktree: %s\n' "$branch" >&2
    exit 4
  fi
fi

base="origin/main"
if git -C "$repo_dir" show-ref --verify --quiet "refs/remotes/origin/$branch"; then
  base="origin/$branch"
fi
exclude_path=$(git -C "$repo_dir" rev-parse --git-path info/exclude 2>/dev/null) || {
  printf 'coo-lane-reference: cannot locate product git exclude file; refusing worktree creation\n' >&2
  exit 4
}
case "$exclude_path" in
  /*) ;;
  *) exclude_path="$repo_dir/$exclude_path" ;;
esac
mkdir -p "$(dirname -- "$exclude_path")" || {
  printf 'coo-lane-reference: cannot prepare product git exclude file; refusing worktree creation\n' >&2
  exit 4
}
if [ ! -f "$exclude_path" ] && ! : > "$exclude_path"; then
  printf 'coo-lane-reference: cannot write product git exclude file; refusing worktree creation\n' >&2
  exit 4
fi
if ! grep -Eq '^[[:space:]]*\.worktrees/?[[:space:]]*$' "$exclude_path"; then
  if ! printf '\n.worktrees/\n' >> "$exclude_path"; then
    printf 'coo-lane-reference: cannot write .worktrees/ to product git exclude file; refusing worktree creation\n' >&2
    exit 4
  fi
fi
mkdir -p "$(dirname -- "$worktree")" "$(dirname -- "$out")" "$workers_dir" || exit 2
if [ "$reuse_worktree" -eq 0 ]; then
  if ! git -C "$repo_dir" worktree add -b "$branch" "$worktree" "$base" >/dev/null 2>&1; then
    printf 'coo-lane-reference: could not create worktree from %s\n' "$base" >&2
    exit 4
  fi
fi

(
  exec 3>"$out"
  while IFS= read -r name; do
    unset "$name"
  done < <(compgen -v | grep '^COO_')
  export COO_PROMPT="$prompt" COO_OUT="$out" COO_LANE="$lane" COO_REPO="$repo" COO_TAG="$tag" COO_WORKTREE="$worktree"
  cd "$worktree" && exec bash -c "$agent_cmd" >&3 2>&1
) &
pid=$!
printf '%s %s\n' "$pid" "$title" > "$workers_dir/$pid"
exit 0
