# Dark Night Purple for interactive Zsh.
autoload -Uz add-zsh-hook vcs_info
zstyle ':vcs_info:*' enable git
zstyle ':vcs_info:git:*' check-for-changes true
zstyle ':vcs_info:git:*' stagedstr ' +'
zstyle ':vcs_info:git:*' unstagedstr ' ~'
zstyle ':vcs_info:git:*' formats '⎇ %b%c%u'
zstyle ':vcs_info:git:*' actionformats '⎇ %b (%a)%c%u'

_dark_night_purple_preexec() {
  typeset -g _dark_night_purple_started=$SECONDS
}

_dark_night_purple_prompt() {
  local last_status=$?
  local -a details
  if (( last_status )); then
    details+=("× $last_status")
  fi
  if [[ -n ${_dark_night_purple_started-} ]]; then
    local elapsed=$(( SECONDS - _dark_night_purple_started ))
    (( elapsed >= 2 )) && details+=("◴ ${elapsed}s")
    unset _dark_night_purple_started
  fi

  vcs_info
  psvar[1]=${PC_WELCOME_NAME:-$USER}
  psvar[2]=${PC_WELCOME_HOST:-${HOST%%.*}}
  psvar[3]=${vcs_info_msg_0_}
  psvar[4]=${(j:  ·  :)details}
}

_dark_night_purple_welcome() {
  add-zsh-hook -d precmd _dark_night_purple_welcome
  local -a quotes=(
    'Trust the Force, but check the logs. — Star Wars inspired'
    'Boldly go where the tests have never gone. — Star Trek inspired'
    'Even a failed experiment reveals a new path. — Portal inspired'
    'Treat the hard part like a boss fight. Learn the pattern, then try again.'
    'Save your progress. Even heroes get to rest.'
  )
  local quote=${quotes[RANDOM % ${#quotes} + 1]}
  print -P -- '%F{141}╭─ ☾ %F{225}%1v%F{183} @ %2v%f  %F{250}◷ %D{%H:%M:%S}%f'
  print -rP -- "%F{141}╰─%f %F{183}$quote%f"
  print
}

PROMPT='%F{141}╭─%f %F{183}☾ %2v%f %F{250}|%f %F{225}👤 %1v%f  %F{147}▸%f %F{255}%24<…<%~%<<%f%(3V.  %F{183}%20<…<%3v%<<%f.)
%F{141}╰─❯%f '
RPROMPT='%(4V.%F{215}%4v%f  .)%(1j.%F{183}↻ %j%f  .)%F{250}◷ %D{%H:%M}%f'
add-zsh-hook preexec _dark_night_purple_preexec
add-zsh-hook precmd _dark_night_purple_prompt
if [[ -t 1 && -o interactive ]]; then
  add-zsh-hook precmd _dark_night_purple_welcome
fi
