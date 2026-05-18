# Customizing Powerlevel10k

Your prompt is configured in `zsh/.p10k.zsh` (symlinked to `~/.p10k.zsh`).

## Interactive setup (recommended)

After Oh My Zsh and Powerlevel10k are installed:

```bash
exec zsh
p10k configure
```

The wizard asks about icons, prompt shape, which segments to show (git, time, etc.), and colors. When you finish, settings are saved to `~/.p10k.zsh`.

Because `~/.p10k.zsh` is a symlink into this repo, your choices are already in `~/dev/pc-config/zsh/.p10k.zsh`. Commit that file to keep your look across reinstalls.

## Share your config with the AI assistant

If you want help tuning the prompt in Cursor:

1. Run `p10k configure` until the prompt looks right in your terminal.
2. Copy the file into the repo (if you edited `~/.p10k.zsh` outside the symlink):

   ```bash
   cp ~/.p10k.zsh ~/dev/pc-config/zsh/.p10k.zsh
   ```

3. Tell the assistant what you want, for example:
   - “Two-line prompt with git on the right”
   - “Show AWS profile and kube context”
   - “Minimal — only directory and exit code”
4. Paste or point at `zsh/.p10k.zsh`, or describe what looked wrong in the wizard.

You can also export a screenshot of your terminal — useful for matching layout and colors.

## Nerd Font (optional but recommended)

For icons (git branch, locks, etc.), install **MesloLGS NF** on Windows and set it in Windows Terminal. Then in `zsh/.p10k.zsh` set:

```zsh
typeset -g POWERLEVEL9K_MODE=nerdfont-complete
```

Re-run `p10k configure` after installing the font.

## Reset to repo default

```bash
git checkout zsh/.p10k.zsh
exec zsh
```
