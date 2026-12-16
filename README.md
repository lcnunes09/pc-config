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

- Oh My Zsh + plugins (each pinned to an exact upstream commit, see `ZSH_SOURCES` in `install.sh`)
- My **Powerlevel10k** prompt
- SSH config template

`install.sh` will ask for your **sudo** password once, your **display name** for the welcome banner, and an **SSH key email** and **passphrase** if it creates a new key.

---

## One-time on Windows (for prompt icons)

Powerlevel10k uses Nerd Font icons. On Windows only:

1. Install [MesloLGS NF](https://github.com/romkatv/powerlevel10k#meslo-nerd-font-patched-for-powerlevel10k) (all 4 `.ttf` files)
2. Windows Terminal → Settings → your Ubuntu profile → **Font** → `MesloLGS NF`

Optional colors: [windows-terminal/README.md](windows-terminal/README.md)

Optional Windows app (Gmail, focus timer, screenshots, system status): [windows-desktop/README.md](windows-desktop/README.md)

---

## After reinstall — SSH

Private keys are **not** in this repo. Either:

- **Restore** a backup of `~/.ssh` from before, or  
- Let `install.sh` create a new key (it asks for a passphrase, so a copied key file is useless on its own), then add it to GitHub:  
  https://github.com/settings/ssh/new  
  (`cat ~/.ssh/id_ed25519.pub`)

---

## Already cloned? Re-run install

```bash
bash ~/dev/pc-config/install.sh
```

---

## Morning check: `sonctka start`

```bash
sonctka start            # fetch every repo in ~/dev, pull what's safe, show the rest
sonctka start --no-pull  # same overview, but never change a repo
sonctka start --root ~/work   # look somewhere else (or set PC_DEV_ROOT)
```

For each repo you get the branch, whether there is anything new on the remote,
and any uncommitted or untracked files. It only pulls when that can't lose
anything: you're on a branch, the working tree has no uncommitted changes, and
the pull is a fast-forward. Repos with local changes, diverged branches,
detached HEADs or fetch errors are listed under **Needs you** and left alone.

It also tidies branches. A local branch whose PR is merged is deleted, and if
you're on it, you're moved to `main` (which is then pulled). It never deletes a
branch with uncommitted changes or with commits that aren't in the merged PR;
those are flagged instead. If you're on a branch whose PR is still open, the
PR link is listed under **PRs to review and merge**. Squash merges are only
recognised through the GitHub CLI (`gh`, run `gh auth login` once); without it,
only normally merged branches whose remote branch was deleted are tidied.
`--no-pull` also means no branch is deleted.

`sonctka` and `pc` are the same program (`pc skills` works too). If zsh says
`correct 'sonctka' to ...?`, the command isn't linked yet: run
`bash ~/dev/pc-config/install.sh --cli-only`, then `rehash`.

---

## Options

```bash
./install.sh --skip-apt   # skip apt packages
./install.sh --skip-ssh   # skip SSH setup
./install.sh --cli-only   # only link the pc / sonctka commands
PC_WELCOME_NAME="Your-Name" SSH_KEY_EMAIL=you@example.com ./install.sh   # fewer prompts
SSH_ALLOW_EMPTY_PASSPHRASE=1 ./install.sh   # new SSH key without a passphrase (not recommended)
```

---

## Personal tweaks

Your **display name** is stored in `~/.zshrc.local` as `PC_WELCOME_NAME`. Change it anytime:

```bash
# edit ~/.zshrc.local, or re-run:
bash ~/dev/pc-config/scripts/setup-welcome.sh
```

To change the welcome messages, edit `zsh/custom/welcome-messages.zsh` in this repo.

To change the prompt later: run `p10k configure` (saves into `zsh/.p10k.zsh` via symlink). Details: [docs/POWERLEVEL10K.md](docs/POWERLEVEL10K.md).

## Dark Night Purple

Add the following to `~/.zshrc.local` to enable the two-line violet prompt with Git branch and change indicators, a right-hand
clock, and a startup banner with local time and a random quote. The right-hand
prompt also shows failures, commands lasting at least two seconds, and active jobs.

```zsh
export PC_CONFIG_THEME=dark-night-purple
# Optional display overrides
# export PC_WELCOME_NAME="Your Name"
# export PC_WELCOME_HOST="Your Host"
```

Open a new Zsh session to apply it. The theme works with Zsh alone.
For a minimal setup, install Zsh and link the checkout's `zsh/.zshrc`
to `~/.zshrc` after backing up any existing configuration.
For the matching Windows Terminal palette, see
[Windows Terminal setup](windows-terminal/README.md).

---

## `pc` command

`install.sh` links `bin/pc` into `~/.local/bin`, so after `exec zsh` you can run:

```bash
pc skills                 # the Claude skills I keep, grouped by stage, with how to use each
pc skills apply           # dry run: which local Claude Code skills would be turned off
pc skills apply --write   # save that to ~/.claude/settings.json (a backup is made first)
pc gstack install         # install gstack's skills, or update them (safe to re-run)
pc help                   # every command, with its options and examples
```

`pc gstack install` follows [gstack's README](https://github.com/garrytan/gstack): it clones gstack into `~/.claude/skills/gstack` (or `git pull`s it if it's already there) and runs `./setup --yes --no-prefix --include <the gstack skills in claude/skills.json>`. It needs `git`. If Bun is missing, `--yes` lets gstack's setup install its own pinned Bun, which also needs `curl`, `sha256sum` and `unzip` (all in `packages.list`); `pc gstack install` checks these first and tells you the `apt-get` line if one is missing. Add `--dry-run` to see the commands first. Afterwards run `pc skills apply --write` to switch off the gstack skills you don't use.

The list lives in **`claude/skills.json`**. It is the only place to edit: `pc skills` prints it and `pc skills apply` uses it.

- **gstack and standalone skills** (`/office-hours`, `/qa`, `security-audit`...) are switched on or off one by one through `skillOverrides` in Claude Code's settings.
- **Plugin skills** (`/matt:tdd`, `/design:ux-copy`...) can only be switched off with their whole plugin, in Claude Code's `/plugin` menu or claude.ai → Settings → Capabilities.
- If Claude Code runs on Windows rather than in WSL, point at its folder: `pc skills apply --claude-dir /mnt/c/Users/<you>/.claude`.

Tests: `make test` (also run on every push by GitHub Actions).
