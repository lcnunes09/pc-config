# Shared by install.sh and scripts/setup-zshrc.sh: how backups are named.
# Load it with `source`; it only defines functions.

# Prints the first free backup name for a path, so an earlier backup is never
# overwritten: <path>.pre-pc-config, then .1, .2...
# The extra ending also stops Oh My Zsh from loading a backed-up *.zsh file.
backup_path() {
  local base="$1.pre-pc-config"
  local path="$base" n=1
  while [[ -e "$path" || -L "$path" ]]; do
    path="$base.$n"
    n=$((n + 1))
  done
  printf '%s\n' "$path"
}
