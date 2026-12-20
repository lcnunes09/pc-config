# pc-config shared zsh settings. Your own ~/.zshrc loads this file (see
# scripts/setup-zshrc.sh). Don't put personal lines here: they belong in
# ~/.zshrc or ~/.zshrc.local, which stay out of git.

[[ -f ~/.zshrc.local ]] && source ~/.zshrc.local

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

  [[ -f ~/.p10k.zsh ]] && source ~/.p10k.zsh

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

alias ll='ls -alFh --color=auto'
alias la='ls -A --color=auto'
alias ..='cd ..'
alias ...='cd ../..'
alias gs='git status -sb'
alias gd='git diff'
alias gco='git checkout'

# User-level commands, including `pc` (linked by install.sh)
[[ ":$PATH:" != *":$HOME/.local/bin:"* ]] && export PATH="$HOME/.local/bin:$PATH"

export NVM_DIR="$HOME/.nvm"
[[ -s "$NVM_DIR/nvm.sh" ]] && . "$NVM_DIR/nvm.sh"

if [[ "${PC_CONFIG_THEME:-}" != dark-night-purple && "${USE_STARSHIP:-0}" == 1 ]] && command -v starship >/dev/null 2>&1; then
  eval "$(starship init zsh)"
fi
