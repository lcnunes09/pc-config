#!/usr/bin/env bash
# Makes ~/.zshrc a small file of your own that loads this repo's zsh config.
# Usage: scripts/setup-zshrc.sh [repo-dir]
#
# Why not a link into the repo? Many installers (nvm, bun, other projects'
# setup scripts) append lines to ~/.zshrc. Through a link those lines would
# land in the tracked zsh/.zshrc. With a loader file they stay on this machine.
#
# Safe to re-run: the loader block is written once and only rewritten when the
# repo has moved. Anything already in ~/.zshrc is moved to a backup, never lost.
set -euo pipefail

# shellcheck source=scripts/lib/backup.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib/backup.sh"

REPO_DIR="$(cd "${1:-$(dirname "${BASH_SOURCE[0]}")/..}" && pwd)"
ZSHRC="$HOME/.zshrc"
REPO_ZSHRC="$REPO_DIR/zsh/.zshrc"
BEGIN="# >>> pc-config >>>"
END="# <<< pc-config <<<"

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!>\033[0m %s\n' "$*"; }

# The block that loads the repo config. %q quotes the path, so a folder name
# with spaces, quotes or `$` can't break the file or run anything.
loader_block() {
  printf '%s\n' "$BEGIN"
  printf 'export PC_CONFIG_REPO=%q\n' "$REPO_DIR"
  printf 'source %q\n' "$REPO_ZSHRC"
  printf '%s\n' "$END"
}

new_zshrc() {
  cat <<'EOF'
# Your own zsh startup file. It is not part of the pc-config repo.
# The block below loads pc-config's shared settings; keep it near the top.
# Lines other tools add here stay on this machine. Your own settings can go
# here or in ~/.zshrc.local.

EOF
  loader_block
}

is_link_into_repo() {
  [[ -L "$ZSHRC" ]] && [[ "$(readlink -f "$ZSHRC")" == "$(readlink -f "$REPO_ZSHRC")" ]]
}

# True when the repo's zsh/.zshrc has changes git doesn't have: lines a tool
# appended through the old link.
repo_zshrc_has_local_changes() {
  git -C "$REPO_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1 || return 1
  ! git -C "$REPO_DIR" diff --quiet -- zsh/.zshrc
}

replace_old_link() {
  if repo_zshrc_has_local_changes; then
    local backup
    backup="$(backup_path "$ZSHRC")"
    cp "$REPO_ZSHRC" "$backup"
    warn "Other tools had added lines to the repo's zsh/.zshrc. A copy is in $backup."
    warn "Move any lines you still want into ~/.zshrc, then run in $REPO_DIR: git restore zsh/.zshrc"
  fi
  rm "$ZSHRC"
  new_zshrc >"$ZSHRC"
  log "~/.zshrc is now your own file that loads pc-config (it was a link into the repo)"
}

back_up_and_replace() {
  local backup
  backup="$(backup_path "$ZSHRC")"
  mv "$ZSHRC" "$backup"
  new_zshrc >"$ZSHRC"
  warn "Your previous ~/.zshrc was moved to $backup. Copy back any lines you still want."
}

# Rewrites only the lines between the markers, so everything else stays.
refresh_block() {
  local current wanted tmp
  current="$(BEGIN_MARK="$BEGIN" END_MARK="$END" awk '
    $0 == ENVIRON["BEGIN_MARK"] { inside = 1 }
    inside { print }
    inside && $0 == ENVIRON["END_MARK"] { exit }
  ' "$ZSHRC")"
  wanted="$(loader_block)"
  if [[ "$current" == "$wanted" ]]; then
    log "~/.zshrc already loads pc-config"
    return
  fi
  tmp="$(mktemp "$ZSHRC.XXXXXX")"
  # Values go in through the environment: awk -v would eat backslashes.
  BEGIN_MARK="$BEGIN" END_MARK="$END" BLOCK="$wanted" awk '
    $0 == ENVIRON["BEGIN_MARK"] { print ENVIRON["BLOCK"]; skipping = 1; next }
    skipping && $0 == ENVIRON["END_MARK"] { skipping = 0; next }
    !skipping { print }
  ' "$ZSHRC" >"$tmp"
  mv "$tmp" "$ZSHRC"
  log "Updated the pc-config block in ~/.zshrc to $REPO_DIR"
}

# Nothing worth saving: a link to a file that is gone, or an empty file.
is_nothing_to_keep() {
  { [[ -L "$ZSHRC" ]] && [[ ! -e "$ZSHRC" ]]; } || { [[ -f "$ZSHRC" && ! -L "$ZSHRC" && ! -s "$ZSHRC" ]]; }
}

main() {
  if is_nothing_to_keep; then
    rm "$ZSHRC"
    new_zshrc >"$ZSHRC"
    log "Created ~/.zshrc that loads pc-config"
  elif is_link_into_repo; then
    replace_old_link
  elif [[ -L "$ZSHRC" ]]; then
    back_up_and_replace
  elif [[ -f "$ZSHRC" ]] && grep -qxF "$BEGIN" "$ZSHRC"; then
    refresh_block
  elif [[ -e "$ZSHRC" ]]; then
    back_up_and_replace
  else
    new_zshrc >"$ZSHRC"
    log "Created ~/.zshrc that loads pc-config"
  fi
}

main "$@"
