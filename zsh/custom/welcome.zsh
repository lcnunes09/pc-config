# Personalized welcome — sourced once per zsh session

[[ -n "${PC_WELCOME_SHOWN:-}" ]] && return 0
export PC_WELCOME_SHOWN=1

# Set in ~/.zshrc.local by install.sh (falls back to system username)
: "${PC_WELCOME_NAME:=${USER}}"

local host os_line git_line tagline
local c_accent=081 c_dim=240 c_ok=082

host="$(hostname -s 2>/dev/null || hostname)"
os_line="$(. /etc/os-release 2>/dev/null && echo "$PRETTY_NAME" || uname -s)"

if [[ -f "${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}/welcome-messages.zsh" ]]; then
  source "${ZSH_CUSTOM}/welcome-messages.zsh"
fi

if typeset -f _pc_welcome_message_for_hour >/dev/null; then
  tagline="$(_pc_welcome_message_for_hour)"
else
  tagline="Ready when you are."
fi

if command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git_line="branch: $(git branch --show-current 2>/dev/null)"
fi

print -P ""
print -P "%F{$c_accent}  Hey, ${PC_WELCOME_NAME}!%f"
print -P "  %F{$c_dim}${tagline}%f"
print -P "%F{$c_dim}  ─────────────────────────────────────────%f"
print -P "  %F{$c_ok}▸%f  %F{$c_dim}host%f     %F{255}${host}%f"
print -P "  %F{$c_ok}▸%f  %F{$c_dim}os%f       ${os_line}"
[[ -n "$git_line" ]] && print -P "  %F{$c_ok}▸%f  %F{$c_dim}git%f      ${git_line}"
print -P "%F{$c_dim}  ─────────────────────────────────────────%f"
print -P "  %F{$c_dim}repo:%f ${PC_CONFIG_REPO:-~/dev/pc-config}  %F{$c_dim}|%f  %F{$c_dim}shell:%f zsh"
print -P ""
