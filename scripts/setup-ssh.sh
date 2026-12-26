#!/usr/bin/env bash
set -euo pipefail

# Some minimal shells and containers leave USER unset.
USER="${USER:-$(id -un)}"

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SSH_DIR="$HOME/.ssh"
KEY_PATH="$SSH_DIR/id_ed25519"
CONFIG_SRC="$REPO_DIR/ssh/config"

warn() { printf '\033[1;33m!!>\033[0m %s\n' "$*"; }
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
  ssh-keygen -t ed25519 -C "$key_email" -f "$KEY_PATH" -N ""
  chmod 600 "$KEY_PATH"
  chmod 644 "${KEY_PATH}.pub"
fi

if [[ -f "${KEY_PATH}.pub" ]]; then
  log "Your public key (add to GitHub/GitLab):"
  echo ""
  cat "${KEY_PATH}.pub"
  echo ""
  log "GitHub: https://github.com/settings/ssh/new"
  log "Test:   ssh -T git@github.com"
else
  # The private key is never touched: rebuilding the public half may ask for its passphrase.
  warn "Missing ${KEY_PATH}.pub, so there is no public key to show."
  warn "To recreate it, run: ssh-keygen -y -f $KEY_PATH > ${KEY_PATH}.pub"
fi
