# Personalized welcome — deferred until after zsh init (Powerlevel10k instant-prompt safe)

[[ -n "${PC_WELCOME_SHOWN:-}" ]] && return 0

_pc_welcome_show() {
  add-zsh-hook -d precmd _pc_welcome_show 2>/dev/null

  [[ -n "${PC_WELCOME_SHOWN:-}" ]] && return
  export PC_WELCOME_SHOWN=1

  : "${PC_WELCOME_NAME:=${USER}}"

  local host os_line git_line tagline cwd_display
  local c_accent=081 c_dim=246 c_label=248 c_ok=082

  host="$(hostname -s 2>/dev/null || hostname)"
  os_line="$(. /etc/os-release 2>/dev/null && echo "$PRETTY_NAME" || uname -s)"

  # Your own messages (copied from zsh/defaults by install.sh) come first; the
  # repo's defaults are the fallback, so a missing file never breaks the banner.
  local _welcome_msgs="${XDG_CONFIG_HOME:-$HOME/.config}/pc-config/welcome-messages.zsh"
  [[ -f "$_welcome_msgs" ]] || _welcome_msgs="${PC_CONFIG_REPO:-$HOME/dev/pc-config}/zsh/defaults/welcome-messages.zsh"
  [[ -f "$_welcome_msgs" ]] && source "$_welcome_msgs"

  if typeset -f _pc_welcome_message_for_hour >/dev/null; then
    tagline="$(_pc_welcome_message_for_hour)"
  else
    tagline="Ready when you are."
  fi

  cwd_display="${PWD/#$HOME/\~}"

  if command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    git_line="$(git branch --show-current 2>/dev/null)"
    git_line="${git_line:-detached}"
  fi

  print -P ""
  print -P "%F{$c_accent}  Hey, ${PC_WELCOME_NAME}!%f"
  print -P "  %F{$c_dim}${tagline}%f"
  print -P "%F{$c_label}  ─────────────────────────────────────────%f"
  print -P "  %F{$c_ok}▸%f  %F{$c_label}host%f     %F{255}${host}%f"
  print -P "  %F{$c_ok}▸%f  %F{$c_label}os%f       ${os_line}"
  print -P "  %F{$c_ok}▸%f  %F{$c_label}cwd%f      %F{255}${cwd_display}%f"
  [[ -n "$git_line" ]] && print -P "  %F{$c_ok}▸%f  %F{$c_label}git%f      ${git_line}"
  print -P "%F{$c_label}  ─────────────────────────────────────────%f"
  print -P ""
}

add-zsh-hook precmd _pc_welcome_show
