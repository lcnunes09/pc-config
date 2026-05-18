#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOCAL_FILE="$HOME/.zshrc.local"
EXAMPLE="$REPO_DIR/zsh/.zshrc.local.example"

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

ensure_local_file() {
  if [[ ! -f "$LOCAL_FILE" ]]; then
    log "Creating ~/.zshrc.local..."
    cp "$EXAMPLE" "$LOCAL_FILE"
  fi
}

has_welcome_name() {
  [[ -f "$LOCAL_FILE" ]] && grep -qE '^[[:space:]]*export PC_WELCOME_NAME=' "$LOCAL_FILE"
}

set_welcome_name() {
  local name="$1"
  if has_welcome_name; then
    sed -i "s/^[[:space:]]*export PC_WELCOME_NAME=.*/export PC_WELCOME_NAME=\"${name//\"/\\\"}\"/" "$LOCAL_FILE"
  else
    printf '\nexport PC_WELCOME_NAME="%s"\n' "$name" >>"$LOCAL_FILE"
  fi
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
