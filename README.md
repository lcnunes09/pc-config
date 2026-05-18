# pc-config

My WSL shell setup in one repo: zsh, Oh My Zsh, Powerlevel10k, welcome messages, and SSH.

---

## Fresh WSL — one command

After installing Ubuntu:

```bash
git clone https://github.com/lcnunes09/pc-config.git ~/dev/pc-config && bash ~/dev/pc-config/install.sh
```

Then reload the shell:

```bash
exec zsh
```

That’s it.

- Oh My Zsh + plugins
- My **Powerlevel10k** prompt
- SSH config template

`install.sh` will ask for your **sudo** password once, your **display name** for the welcome banner, and an **SSH key email** if it creates a new key.

---

## One-time on Windows (for prompt icons)

Powerlevel10k uses Nerd Font icons. On Windows only:

1. Install [MesloLGS NF](https://github.com/romkatv/powerlevel10k#meslo-nerd-font-patched-for-powerlevel10k) (all 4 `.ttf` files)
2. Windows Terminal → Settings → your Ubuntu profile → **Font** → `MesloLGS NF`

Optional colors: [windows-terminal/README.md](windows-terminal/README.md)

---

## After reinstall — SSH

Private keys are **not** in this repo. Either:

- **Restore** a backup of `~/.ssh` from before, or  
- Let `install.sh` create a new key, then add it to GitHub:  
  https://github.com/settings/ssh/new  
  (`cat ~/.ssh/id_ed25519.pub`)

---

## Already cloned? Re-run install

```bash
bash ~/dev/pc-config/install.sh
```

---

## Options

```bash
./install.sh --skip-apt   # skip apt packages
./install.sh --skip-ssh   # skip SSH setup
PC_WELCOME_NAME="Your-Name" SSH_KEY_EMAIL=you@example.com ./install.sh   # non-interactive
```

---

## Personal tweaks

Your **display name** is stored in `~/.zshrc.local` as `PC_WELCOME_NAME` (not in git). Change it anytime:

```bash
# edit ~/.zshrc.local, or re-run:
bash ~/dev/pc-config/scripts/setup-welcome.sh
```

To change the welcome messages, edit `zsh/custom/welcome-messages.zsh` in this repo.

To change the prompt later: run `p10k configure` (saves into `zsh/.p10k.zsh` via symlink). Details: [docs/POWERLEVEL10K.md](docs/POWERLEVEL10K.md).
