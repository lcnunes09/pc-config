# Fallback prompt when Powerlevel10k is not installed yet.
# Segments: user@host | path | git branch

autoload -Uz vcs_info
precmd() { vcs_info }
zstyle ':vcs_info:git:*' formats ' %F{081}on %b%f'
zstyle ':vcs_info:*' enable git

setopt PROMPT_SUBST

PROMPT='%F{045}%n%f%F{240}@%F{081}%m%f %F{081}%~%f${vcs_info_msg_0_} %F{240}»%f '
RPROMPT='%F{240}%*%f'
