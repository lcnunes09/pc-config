# Dark Night Purple for interactive Zsh.
autoload -Uz add-zsh-hook vcs_info
zstyle ':vcs_info:*' enable git
zstyle ':vcs_info:git:*' formats ' ⎇ %b'
zstyle ':vcs_info:git:*' actionformats ' ⎇ %b (%a)'

_dark_night_purple_prompt() {
  vcs_info
  psvar[1]=${PC_WELCOME_NAME:-$USER}
  psvar[2]=${PC_WELCOME_HOST:-${HOST%%.*}}
  psvar[3]=${vcs_info_msg_0_}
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
  print -P -- '%F{141}✦ %1v @ %2v%f  %F{250}◷ %D{%H:%M:%S}%f'
  print -rP -- "%F{183}$quote%f"
  print
}

PROMPT='%F{183}✦ %1v%f%F{141}@%2v%f  %F{255}%~%f%F{147}%3v%f %(?.%F{141}.%F{203})❯%f '
RPROMPT=''
add-zsh-hook precmd _dark_night_purple_prompt
if [[ -t 1 && -o interactive ]]; then
  add-zsh-hook precmd _dark_night_purple_welcome
fi
