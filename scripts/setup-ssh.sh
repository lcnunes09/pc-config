#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SSH_DIR="$HOME/.ssh"
KEY_PATH="$SSH_DIR/id_ed25519"
CONFIG_SRC="$REPO_DIR/ssh/config"

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

mkdir -p "$SSH_DIR"
chmod 700 "$SSH_DIR"

if [[ ! -f "$CONFIG_SRC" ]]; then
  echo "Missing ssh/config in repo" >&2
  exit 1
fi

if [[ ! -f "$SSH_DIR/config" ]]; then
  log "Installing SSH config..."
  cp "$CONFIG_SRC" "$SSH_DIR/config"
  chmod 600 "$SSH_DIR/config"
else
  log "SSH config already exists at ~/.ssh/config (not overwritten)"
fi

if [[ -f "$KEY_PATH" ]]; then
  log "SSH key already exists: $KEY_PATH"
else
  log "Generating new Ed25519 SSH key..."
  echo ""
  if [[ -n "${SSH_KEY_EMAIL:-}" ]]; then
    key_email="$SSH_KEY_EMAIL"
  else
    read -rp "Email for SSH key comment (e.g. you@example.com): " key_email
    key_email="${key_email:-$USER@$(hostname)}"
  fi
  # Create the key in a temp folder first and only link it into place once it
  # is finished, so a cancelled or rejected run never leaves a half-made key
  # at ~/.ssh/id_ed25519 (which later runs would treat as "already exists").
  staging="$(mktemp -d "$SSH_DIR/.pc-config-key.XXXXXXXX")"
  trap 'rm -f -- "$staging/key" "$staging/key.pub"; rmdir -- "$staging" 2>/dev/null || true' EXIT
  if [[ "${SSH_ALLOW_EMPTY_PASSPHRASE:-0}" == 1 ]]; then
    ssh-keygen -q -t ed25519 -C "$key_email" -f "$staging/key" -N ""
  else
    # A passphrase means a copied or leaked key file is useless on its own.
    # ~/.ssh/config has AddKeysToAgent, so an ssh-agent only asks once a session.
    log "Choose a passphrase to protect this key (SSH_ALLOW_EMPTY_PASSPHRASE=1 skips it)."
    ssh-keygen -q -t ed25519 -C "$key_email" -f "$staging/key" || exit 1
    if ssh-keygen -y -P '' -f "$staging/key" >/dev/null 2>&1; then
      echo "The key has no passphrase. Run setup again and enter one." >&2
      exit 1
    fi
  fi
  # Hard links keep the exact file ssh-keygen wrote (and its permissions).
  ln -- "$staging/key" "$KEY_PATH"
  if ! ln -- "$staging/key.pub" "${KEY_PATH}.pub"; then
    rm -f -- "$KEY_PATH"
    exit 1
  fi
  chmod 600 "$KEY_PATH"
  chmod 644 "${KEY_PATH}.pub"
fi

log "Your public key (add to GitHub/GitLab):"
echo ""
cat "${KEY_PATH}.pub"
echo ""
log "GitHub: https://github.com/settings/ssh/new"
log "Test:   ssh -T git@github.com"
