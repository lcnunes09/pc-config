#!/usr/bin/env bash
# Bootstrap WSL dev environment from this repo.
# Usage: ./install.sh [--skip-apt] [--skip-ssh] [--cli-only]
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKIP_APT=false
SKIP_SSH=false
CLI_ONLY=false

parse_args() {
  local arg
  for arg in "$@"; do
    case "$arg" in
      --skip-apt) SKIP_APT=true ;;
      --skip-ssh) SKIP_SSH=true ;;
      --cli-only) CLI_ONLY=true ;;
      -h|--help)
        echo "Usage: ./install.sh [--skip-apt] [--skip-ssh] [--cli-only]"
        echo "  --cli-only  only (re)link the pc and sonctka commands, nothing else"
        exit 0
        ;;
      *)
        echo "Unknown option: $arg" >&2
        exit 1
        ;;
    esac
  done
}

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!>\033[0m %s\n' "$*"; }

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

link_path() {
  local src="$1" dest="$2"
  mkdir -p "$(dirname "$dest")"
  ln -sfn "$src" "$dest"
}

install_apt_packages() {
  if [[ "$SKIP_APT" == true ]]; then
    warn "Skipping apt package install (--skip-apt)"
    return
  fi
  log "Installing apt packages..."
  sudo apt-get update -qq
  xargs -a "$REPO_DIR/packages.list" sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq
}

# Oh My Zsh and its add-ons, each pinned to one exact upstream commit.
# Pinning means a reinstall gets the code we already ran, not whatever is on
# upstream's main today, and we never pipe a downloaded script into `sh`.
# To update one: pick the new commit on GitHub, paste its full 40-char hash here.
# Format: URL  COMMIT  DESTINATION, where ZSH means ~/.oh-my-zsh and ZSH_CUSTOM
# means $ZSH_CUSTOM (default ~/.oh-my-zsh/custom). Oh My Zsh must stay first:
# an existing folder counts as installed, and the add-ons live inside it.
ZSH_SOURCES=(
  "https://github.com/ohmyzsh/ohmyzsh.git 2dee1cb94f5221de0bc13f4f3fa3680d58207f9e ZSH"
  "https://github.com/romkatv/powerlevel10k.git 610ca4e33874c424acf85b3a533b0a63ba92dfdb ZSH_CUSTOM/themes/powerlevel10k"
  "https://github.com/zsh-users/zsh-autosuggestions.git 85919cd1ffa7d2d5412f6d3fe437ebdbeeec4fc5 ZSH_CUSTOM/plugins/zsh-autosuggestions"
  "https://github.com/zsh-users/zsh-syntax-highlighting.git e6683f20e5c38d3e5447f45845d04ddda75d0f23 ZSH_CUSTOM/plugins/zsh-syntax-highlighting"
)

# Download exactly REVISION of URL into DESTINATION, unless DESTINATION exists.
# Work happens in a temp folder next to DESTINATION and is moved into place
# only when it fully succeeded, so a failed run never leaves a half install
# that the next run would mistake for a finished one.
install_pinned_source() {
  local url="$1" revision="$2" destination="$3" staging
  if [[ -d "$destination" ]]; then
    log "Already installed: ${destination/#$HOME/\~}"
    return
  fi
  log "Installing ${url##*/} at ${revision:0:7}..."
  mkdir -p "$(dirname "$destination")"
  staging="$(mktemp -d "$(dirname "$destination")/.pc-config-download.XXXXXXXX")"
  if git init -q "$staging" &&
    git -C "$staging" remote add origin "$url" &&
    git -C "$staging" fetch -q --depth=1 origin "$revision" &&
    git -C "$staging" checkout -q --detach FETCH_HEAD &&
    [[ "$(git -C "$staging" rev-parse HEAD)" == "$revision" ]] &&
    mv -T "$staging" "$destination"; then
    return
  fi
  rm -rf -- "$staging"
  warn "Could not install $url at $revision"
  return 1
}

install_oh_my_zsh() {
  local custom="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}"
  local entry url revision destination
  for entry in "${ZSH_SOURCES[@]}"; do
    read -r url revision destination <<<"$entry"
    destination="${destination/#ZSH_CUSTOM/$custom}"
    destination="${destination/#ZSH/$HOME/.oh-my-zsh}"
    install_pinned_source "$url" "$revision" "$destination"
  done
}

link_dotfiles() {
  log "Linking dotfiles from repo..."
  link_path "$REPO_DIR/zsh/.zshrc" "$HOME/.zshrc"
  link_path "$REPO_DIR/zsh/.p10k.zsh" "$HOME/.p10k.zsh"

  local custom="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}"
  mkdir -p "$custom"
  link_path "$REPO_DIR/zsh/custom/welcome.zsh" "$custom/welcome.zsh"
  link_path "$REPO_DIR/zsh/custom/welcome-messages.zsh" "$custom/welcome-messages.zsh"
  link_path "$REPO_DIR/zsh/custom/themes/pc-config.zsh-theme" \
    "$custom/themes/pc-config.zsh-theme"

  mkdir -p "$HOME/.config"
  link_path "$REPO_DIR/config/starship.toml" "$HOME/.config/starship.toml"
}

# Commands from bin/ (`pc skills`, `sonctka start`). ~/.local/bin is added to
# PATH in zsh/.zshrc. If zsh offers to "correct" one of these names, the link
# is missing: run ./install.sh --cli-only, then `rehash`.
CLI_COMMANDS=(pc sonctka)

link_cli() {
  local cmd
  for cmd in "${CLI_COMMANDS[@]}"; do
    chmod +x "$REPO_DIR/bin/$cmd"
    link_path "$REPO_DIR/bin/$cmd" "$HOME/.local/bin/$cmd"
  done
  log "Linked ${CLI_COMMANDS[*]} into ~/.local/bin"
}

set_default_shell() {
  local zsh_path
  zsh_path="$(command -v zsh)"
  if [[ "$(getent passwd "$USER" | cut -d: -f7)" != "$zsh_path" ]]; then
    log "Setting default shell to zsh (may prompt for password)..."
    chsh -s "$zsh_path"
  else
    log "Default shell is already zsh"
  fi
}

preflight() {
  if ! command -v zsh >/dev/null 2>&1; then
    if [[ "$SKIP_APT" == true ]]; then
      echo "zsh is not installed. Run: sudo apt install -y zsh" >&2
      echo "Or re-run without --skip-apt to install packages from packages.list" >&2
      exit 1
    fi
  fi
}

main() {
  parse_args "$@"
  log "pc-config installer (repo: $REPO_DIR)"
  if [[ "$CLI_ONLY" == true ]]; then
    link_cli
    log "Done! Run: rehash  (then try: sonctka start)"
    return
  fi
  chmod +x "$REPO_DIR/install.sh" "$REPO_DIR/scripts/setup-welcome.sh" \
    "$REPO_DIR/scripts/setup-ssh.sh" 2>/dev/null || true
  require_cmd git
  preflight

  install_apt_packages
  install_oh_my_zsh
  link_dotfiles
  link_cli

  log "Setting up welcome name..."
  bash "$REPO_DIR/scripts/setup-welcome.sh"

  if [[ "$SKIP_SSH" != true ]]; then
  log "Running SSH setup..."
    bash "$REPO_DIR/scripts/setup-ssh.sh"
  fi

  set_default_shell

  log "Done! Run: exec zsh  (then try: sonctka start)"
  warn "Install MesloLGS NF in Windows Terminal for prompt icons — see README.md"
}

# Only run when executed, not when sourced (the tests load the functions).
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
