# pc-config shared zsh settings. Your own ~/.zshrc loads this file (see
# scripts/setup-zshrc.sh). Don't put personal lines here: they belong in
# ~/.zshrc or ~/.zshrc.local, which stay out of git.

# Read first: it holds settings the rest of this file needs, like the theme.
[[ -f ~/.zshrc.local ]] && source ~/.zshrc.local

# Your aliases win. This file defines its own aliases further down, after Oh My
# Zsh has set theirs, so a later definition would silently replace yours. Note
# which aliases exist now (yours, from ~/.zshrc.local), then put them back after
# Oh My Zsh has loaded, and skip this file's own alias of the same name.
typeset -A _pc_user_aliases
_pc_user_aliases=("${(@kv)aliases}")
_pc_default_alias() { (( ${+_pc_user_aliases[$1]} )) || alias -- "$1=$2" }

if [[ ${PC_CONFIG_THEME:-} == dark-night-purple ]]; then
  source "${${(%):-%N}:A:h}/custom/themes/dark-night-purple.zsh-theme"
else
  # Powerlevel10k instant prompt (keep near top)
  if [[ -r "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh" ]]; then
    source "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh"
  fi

  export ZSH="$HOME/.oh-my-zsh"
  export PC_CONFIG_REPO="${PC_CONFIG_REPO:-$HOME/dev/pc-config}"

  if [[ -d "${ZSH_CUSTOM:-$ZSH/custom}/themes/powerlevel10k" ]]; then
    ZSH_THEME="powerlevel10k/powerlevel10k"
  else
    ZSH_THEME="pc-config"
  fi

  plugins=(
    git
    docker
    npm
    sudo
    zsh-autosuggestions
    zsh-syntax-highlighting
  )

  source "$ZSH/oh-my-zsh.sh"

  # Your own prompt settings (install.sh copies the default there once), else the
  # repo's default, so a missing file still gives a working prompt.
  if [[ -f ~/.p10k.zsh ]]; then
    source ~/.p10k.zsh
  elif [[ -f "$PC_CONFIG_REPO/zsh/defaults/p10k.zsh" ]]; then
    source "$PC_CONFIG_REPO/zsh/defaults/p10k.zsh"
  fi

  # After init (deferred via precmd — safe for Powerlevel10k instant prompt)
  [[ -f "${ZSH_CUSTOM:-$ZSH/custom}/welcome.zsh" ]] && source "${ZSH_CUSTOM}/welcome.zsh"

fi

HISTSIZE=50000
SAVEHIST=50000
HISTFILE=~/.zsh_history
setopt SHARE_HISTORY HIST_IGNORE_ALL_DUPS HIST_REDUCE_BLANKS
setopt AUTO_CD CORRECT
# Treat `# text` typed or pasted at the prompt as a comment, as bash does.
setopt INTERACTIVE_COMMENTS
bindkey -e

for _pc_name _pc_value in "${(@kv)_pc_user_aliases}"; do
  alias -- "$_pc_name=$_pc_value"
done
unset _pc_name _pc_value

_pc_default_alias ll 'ls -alFh --color=auto'
_pc_default_alias la 'ls -A --color=auto'
_pc_default_alias .. 'cd ..'
_pc_default_alias ... 'cd ../..'
_pc_default_alias gs 'git status -sb'
_pc_default_alias gd 'git diff'
_pc_default_alias gco 'git checkout'
unset -f _pc_default_alias
unset _pc_user_aliases

# User-level commands, including `pc` (linked by install.sh)
[[ ":$PATH:" != *":$HOME/.local/bin:"* ]] && export PATH="$HOME/.local/bin:$PATH"

export NVM_DIR="$HOME/.nvm"
[[ -s "$NVM_DIR/nvm.sh" ]] && . "$NVM_DIR/nvm.sh"

if [[ "${PC_CONFIG_THEME:-}" != dark-night-purple && "${USE_STARSHIP:-0}" == 1 ]] && command -v starship >/dev/null 2>&1; then
  eval "$(starship init zsh)"
fi
