# Shared by install.sh and every script in scripts/: how progress and problems
# are printed, so they all look the same. Load it with `source`; it only defines
# functions.

# Progress: a cyan arrow, then the text.
log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

# Something the user should read: a yellow arrow, then the text.
warn() { printf '\033[1;33m!!>\033[0m %s\n' "$*"; }
