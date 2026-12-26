# Shared by install.sh: fetching extra pieces of Oh My Zsh. Load it with
# `source`; it only defines functions, and it needs log() from messages.sh.

# Clones a repository into a folder, unless that folder is already there.
# Usage: clone_once <name shown to the user> <repository address> <folder>
# Only the latest commit is fetched (--depth=1): the history is not needed to use it.
clone_once() {
  local name="$1" url="$2" dest="$3"
  [[ -d "$dest" ]] && return 0
  log "Installing $name..."
  git clone --depth=1 "$url" "$dest"
}
