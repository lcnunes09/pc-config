# Customizing Powerlevel10k

Your prompt is configured in `~/.p10k.zsh`, your own file. `install.sh` copies the repo's default (`zsh/defaults/p10k.zsh`) there once and never overwrites it.

## Interactive setup (recommended)

After Oh My Zsh and Powerlevel10k are installed:

```bash
exec zsh
p10k configure
```

The wizard asks about icons, prompt shape, which segments to show (git, time, etc.), and colors. When you finish, settings are saved to `~/.p10k.zsh`.

Because `~/.p10k.zsh` is outside the repo, `git pull` never conflicts with it. To keep your look across machines, copy that file to a private place of your own (a dotfiles repo, for example). Don't commit it to a public fork if it holds anything personal.

## Share your config with an AI assistant

If you want help tuning the prompt:

1. Run `p10k configure` until the prompt looks right in your terminal.
2. Tell the assistant what you want, for example:
   - "Two-line prompt with git on the right"
   - "Show AWS profile and kube context"
   - "Minimal: only directory and exit code"
3. Paste the relevant lines of `~/.p10k.zsh`, or describe what looked wrong in the wizard.

You can also export a screenshot of your terminal, which helps with layout and colors.

## Nerd Font (optional but recommended)

For icons (git branch, locks, etc.), install **MesloLGS NF** on Windows and set it in Windows Terminal. Then in `~/.p10k.zsh` set:

```zsh
typeset -g POWERLEVEL9K_MODE=nerdfont-v3
```

That is already the default in the file `install.sh` copies. Re-run `p10k configure` after installing the font, and it picks the right value for you.

## Reset to repo default

```bash
cp ~/.p10k.zsh ~/.p10k.zsh.mine
cp ~/dev/pc-config/zsh/defaults/p10k.zsh ~/.p10k.zsh
exec zsh
```
