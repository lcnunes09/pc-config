#!/usr/bin/env bash
# Bootstrap WSL dev environment from this repo.
# Usage: ./install.sh [--skip-apt] [--skip-ssh] [--cli-only]
set -euo pipefail

# Some minimal shells and containers leave USER unset.
USER="${USER:-$(id -un)}"

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib/backup.sh
source "$REPO_DIR/scripts/lib/backup.sh"

SKIP_APT=false
SKIP_SSH=false
CLI_ONLY=false

for arg in "$@"; do
  case "$arg" in
    --skip-apt) SKIP_APT=true ;;
    --skip-ssh) SKIP_SSH=true ;;
    --cli-only) CLI_ONLY=true ;;
    -h|--help)
      echo "Usage: ./install.sh [--skip-apt] [--skip-ssh] [--cli-only]"
      echo "  --cli-only  only (re)link the pc command, nothing else"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!>\033[0m %s\n' "$*"; }

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

# True for a link an earlier install made before the repo was moved: it points at
# the same file of a repo that is no longer there, so there is nothing to keep.
is_link_to_moved_repo() {
  local src="$1" dest="$2"
  [[ -L "$dest" && ! -e "$dest" ]] && [[ "$(readlink "$dest")" == */"${src#"$REPO_DIR"/}" ]]
}

# Links dest to a file in this repo. Anything else already at dest (a file, a
# folder or a link to somewhere else) is moved to a backup first, never lost.
link_path() {
  local src="$1" dest="$2" backup
  # Already the same file: linked by an earlier run, or dest is inside the repo.
  if [[ "$dest" -ef "$src" ]]; then
    return
  fi
  mkdir -p "$(dirname "$dest")"
  if [[ -e "$dest" || -L "$dest" ]] && ! is_link_to_moved_repo "$src" "$dest"; then
    backup="$(backup_path "$dest")"
    mv "$dest" "$backup"
    warn "Your previous $dest was moved to $backup"
  fi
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

install_oh_my_zsh() {
  if [[ -d "$HOME/.oh-my-zsh" ]]; then
    log "Oh My Zsh already installed"
  else
    log "Installing Oh My Zsh..."
    RUNZSH=no CHSH=no KEEP_ZSHRC=yes \
      sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)"
  fi

  local custom="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}"

  if [[ ! -d "$custom/themes/powerlevel10k" ]]; then
    log "Installing Powerlevel10k theme..."
    git clone --depth=1 https://github.com/romkatv/powerlevel10k.git \
      "$custom/themes/powerlevel10k"
  fi

  if [[ ! -d "$custom/plugins/zsh-autosuggestions" ]]; then
    log "Installing zsh-autosuggestions..."
    git clone --depth=1 https://github.com/zsh-users/zsh-autosuggestions \
      "$custom/plugins/zsh-autosuggestions"
  fi

  if [[ ! -d "$custom/plugins/zsh-syntax-highlighting" ]]; then
    log "Installing zsh-syntax-highlighting..."
    git clone --depth=1 https://github.com/zsh-users/zsh-syntax-highlighting \
      "$custom/plugins/zsh-syntax-highlighting"
  fi
}

# True when dest is a link into this repo: what older installs made for files
# that are now personal copies. A link to anything else is the user's own.
is_link_into_repo() {
  [[ -L "$1" && "$(readlink "$1")" == "$REPO_DIR"/* ]]
}

# Gives the user their own copy of a file the repo only has a default of, so
# editing it never conflicts with `git pull`. A copy that exists is never touched
# (nothing is replaced, so nothing needs a backup). An old link into the repo is
# replaced by a copy of what it pointed at, so edits made through it are kept;
# if that file is gone, the default is used.
seed_personal_file() {
  local default="$1" dest="$2"
  if is_link_into_repo "$dest"; then
    if [[ -e "$dest" ]]; then
      cp -L "$dest" "$dest.tmp-pc-config" && mv -f "$dest.tmp-pc-config" "$dest"
    else
      rm -f "$dest"
    fi
    [[ -e "$dest" ]] && log "$dest is now your own copy, no longer a link into the repo"
  fi
  if [[ -e "$dest" || -L "$dest" ]]; then
    return
  fi
  mkdir -p "$(dirname "$dest")"
  cp "$default" "$dest"
  log "Created $dest from the repo's default. It is yours to edit."
}

# Older installs linked the welcome messages into Oh My Zsh's folder. Keeps what
# that link pointed at as the user's own messages (if it was not made yet), then
# removes the link. A real file there is not ours, so it is left alone.
retire_old_messages_link() {
  local old="$1/welcome-messages.zsh" mine="$2"
  is_link_into_repo "$old" || return 0
  if [[ -e "$old" && ! -e "$mine" ]]; then
    mkdir -p "$(dirname "$mine")"
    cp -L "$old" "$mine"
  fi
  rm -f "$old"
}

link_dotfiles() {
  log "Setting up ~/.zshrc to load the repo's zsh config..."
  bash "$REPO_DIR/scripts/setup-zshrc.sh" "$REPO_DIR"

  log "Linking dotfiles from repo..."
  seed_personal_file "$REPO_DIR/zsh/defaults/p10k.zsh" "$HOME/.p10k.zsh"

  # Welcome messages used to be linked here. Oh My Zsh loads every *.zsh in this
  # folder, so the file now lives in your config folder instead.
  local custom_dir="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}"
  local messages="${XDG_CONFIG_HOME:-$HOME/.config}/pc-config/welcome-messages.zsh"
  retire_old_messages_link "$custom_dir" "$messages"
  seed_personal_file "$REPO_DIR/zsh/defaults/welcome-messages.zsh" "$messages"

  local custom="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}"
  mkdir -p "$custom"
  link_path "$REPO_DIR/zsh/custom/welcome.zsh" "$custom/welcome.zsh"
  link_path "$REPO_DIR/zsh/custom/themes/pc-config.zsh-theme" \
    "$custom/themes/pc-config.zsh-theme"

  mkdir -p "$HOME/.config"
  link_path "$REPO_DIR/config/starship.toml" "$HOME/.config/starship.toml"
}

# Commands from bin/ (`pc skills`, `pc start`). ~/.local/bin is added to
# PATH in zsh/.zshrc. If zsh offers to "correct" one of these names, the link
# is missing: run ./install.sh --cli-only, then `rehash`.
# Want another name for pc? Add `alias myname=pc` to ~/.zshrc.local.
CLI_COMMANDS=(pc)

link_cli() {
  local cmd
  for cmd in "${CLI_COMMANDS[@]}"; do
    chmod +x "$REPO_DIR/bin/$cmd"
    link_path "$REPO_DIR/bin/$cmd" "$HOME/.local/bin/$cmd"
  done
  log "Linked ${CLI_COMMANDS[*]} into ~/.local/bin"
  prune_stale_cli_links
}

# Removes links in ~/.local/bin that point into this repo's bin/ at a file that
# no longer exists (a command that was renamed or removed). Links to anything
# else are never touched.
prune_stale_cli_links() {
  local link target
  for link in "$HOME/.local/bin"/*; do
    [[ -L "$link" && ! -e "$link" ]] || continue
    target="$(readlink "$link")"
    if [[ "$target" == "$REPO_DIR/bin/"* ]]; then
      rm -f "$link"
      log "Removed stale link $link (its command is gone from bin/)"
    fi
  done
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
  log "pc-config installer (repo: $REPO_DIR)"
  if [[ "$CLI_ONLY" == true ]]; then
    link_cli
    log "Done! Run: rehash  (then try: pc start)"
    return
  fi
  chmod +x "$REPO_DIR/install.sh" "$REPO_DIR/scripts/setup-welcome.sh" \
    "$REPO_DIR/scripts/setup-ssh.sh" "$REPO_DIR/scripts/setup-zshrc.sh" 2>/dev/null || true
  require_cmd git
  require_cmd curl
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

  log "Done! Run: exec zsh  (then try: pc start)"
  warn "Install MesloLGS NF in Windows Terminal for prompt icons — see README.md"
}

main "$@"
