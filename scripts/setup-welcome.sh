#!/usr/bin/env bash
set -euo pipefail

# Some minimal shells and containers leave USER unset.
USER="${USER:-$(id -un)}"

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/lib/messages.sh
source "$REPO_DIR/scripts/lib/messages.sh"
LOCAL_FILE="$HOME/.zshrc.local"
EXAMPLE="$REPO_DIR/zsh/.zshrc.local.example"


ensure_local_file() {
  if [[ ! -f "$LOCAL_FILE" ]]; then
    log "Creating ~/.zshrc.local..."
    cp "$EXAMPLE" "$LOCAL_FILE"
  fi
}

has_welcome_name() {
  [[ -f "$LOCAL_FILE" ]] && grep -qE '^[[:space:]]*export PC_WELCOME_NAME=' "$LOCAL_FILE"
}

# Wraps text in double quotes so a shell reads it back exactly as typed. The
# four characters that still mean something inside double quotes are escaped,
# so a name like $(rm -rf ~) is saved as text and never runs in a new terminal.
shell_quote() {
  local text="$1"
  text="${text//\\/\\\\}"
  text="${text//\"/\\\"}"
  text="${text//\$/\\\$}"
  text="${text//\`/\\\`}"
  printf '"%s"' "$text"
}

# Only called when no name is saved yet, so it only ever appends.
set_welcome_name() {
  printf '\nexport PC_WELCOME_NAME=%s\n' "$(shell_quote "$1")" >>"$LOCAL_FILE"
}

main() {
  ensure_local_file

  if has_welcome_name; then
    log "Welcome name already set in ~/.zshrc.local"
    return 0
  fi

  local default_name="${USER^}"
  local welcome_name=""

  if [[ -n "${PC_WELCOME_NAME:-}" ]]; then
    welcome_name="$PC_WELCOME_NAME"
  else
    echo ""
    read -rp "What name should appear in the welcome message? [${default_name}]: " welcome_name
    welcome_name="${welcome_name:-$default_name}"
  fi

  set_welcome_name "$welcome_name"
  log "Welcome name set to: $welcome_name"
}

main "$@"
