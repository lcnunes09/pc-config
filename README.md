# pc-config

A ready-made zsh setup for Ubuntu on Windows (WSL), installed with one command:
Oh My Zsh, the Powerlevel10k prompt, a time-of-day welcome banner, an SSH
config, and `pc`, a small helper command for your repos and Claude Code skills.

It's built to be **forked**: everything personal (your name, your settings, your
skills list) lives in files outside the repo, so your fork stays easy to update.

Works on Ubuntu under WSL. Plain Ubuntu works too; the Windows Terminal parts
just don't apply.

---

## What it changes on your machine

Read this before running a script from the internet. `install.sh`:

| What | Where | Notes |
| --- | --- | --- |
| Installs apt packages | system | The list is in [`packages.list`](packages.list). Needs `sudo` once. Skip with `--skip-apt`. |
| Installs Oh My Zsh, Powerlevel10k, zsh-autosuggestions, zsh-syntax-highlighting | `~/.oh-my-zsh` | Skipped if already there. |
| Makes `~/.zshrc` a small file of your own that loads [`zsh/.zshrc`](zsh/.zshrc) from this repo | `~` | An existing `~/.zshrc` with content is moved to `~/.zshrc.pre-pc-config` first, never deleted. An empty one, or a link to a file that is gone, is just replaced. See [Your `~/.zshrc`](#your-zshrc). |
| Copies the default prompt settings once | `~/.p10k.zsh` | Your own file from then on: an existing one is never touched. A link into the repo left by an older install becomes a copy that keeps your edits. See [Your prompt and welcome messages](#your-prompt-and-welcome-messages). |
| Copies the default welcome messages once | `~/.config/pc-config/welcome-messages.zsh` (or under `$XDG_CONFIG_HOME`) | Same rules as the prompt file. |
| Links the welcome banner, theme and Starship config to this repo | `~/.oh-my-zsh/custom`, `~/.config/starship.toml` | Existing ones are backed up first. |
| Creates `~/.zshrc.local` from the example and asks for a display name | `~` | Your personal file. Never committed. Any characters in the name are saved as plain text, so `$(...)` or quotes can't run or break new terminals. |
| Copies an SSH config, and creates an Ed25519 key if you have none | `~/.ssh` | An existing `~/.ssh/config` or key is never overwritten. If a key has lost its `.pub` file, the installer says so and carries on. Skip with `--skip-ssh`. |
| Links the `pc` command | `~/.local/bin/pc` | An existing `pc` there is backed up first. Also removes links there that point at commands this repo no longer has. |
| Sets your default shell to zsh | your account | May ask for your password. |

It is safe to run again: every step checks what is already there.

### Backups

The installer never deletes a file of yours to make room for its own. It moves
the old one next to the new one, with `.pre-pc-config` at the end of the name
(for example `~/.p10k.zsh.pre-pc-config`), and prints where it went. If that
name is taken it uses `.pre-pc-config.1`, `.2` and so on, so an earlier backup
is never overwritten. Links left behind by a copy of this repo that you moved
are simply updated.

---

## Quick start

1. **Fork** this repo on GitHub (button at the top right), so you can keep your own changes.
2. Clone your fork and run the installer (replace `<you>` with your GitHub username):

   ```bash
   git clone https://github.com/<you>/pc-config.git ~/dev/pc-config
   bash ~/dev/pc-config/install.sh
   exec zsh
   ```

3. **Windows only, for prompt icons:** install the
   [MesloLGS NF](https://github.com/romkatv/powerlevel10k#meslo-nerd-font-patched-for-powerlevel10k)
   font (all 4 `.ttf` files), then in Windows Terminal → Settings → your Ubuntu
   profile → **Font**, pick `MesloLGS NF`. Optional colours:
   [windows-terminal/README.md](windows-terminal/README.md).

Installer options:

| Command | What it does |
| --- | --- |
| `./install.sh --skip-apt` | Don't install apt packages |
| `./install.sh --skip-ssh` | Don't touch `~/.ssh` |
| `./install.sh --cli-only` | Only (re)link the `pc` command |
| `PC_WELCOME_NAME="Your-Name" SSH_KEY_EMAIL=you@example.com ./install.sh` | Install without asking any questions |

---

## Make it yours

Personal settings go in files outside the repo, so `git pull` from the
original never conflicts with them.

| To change | Edit | In git? |
| --- | --- | --- |
| Your display name, host name, theme, git identity, aliases | `~/.zshrc.local` (example: [`zsh/.zshrc.local.example`](zsh/.zshrc.local.example)) | No |
| Your own name for the `pc` command | `~/.zshrc.local`: `alias myname=pc` | No |
| Your own version of an alias this repo sets (`ll`, `la`, `gs`, `gd`, `gco`, `..`, `...`) | `~/.zshrc.local`: for example `alias gs='git status'`. Yours always wins, over this repo's and Oh My Zsh's | No |
| Your Claude skills list | `~/.config/pc-config/skills.json` (copy [`claude/skills.json`](claude/skills.json) there first) | No |
| Where `pc start` looks for repos | `export PC_DEV_ROOT=~/code` in `~/.zshrc.local` | No |
| Welcome messages | `~/.config/pc-config/welcome-messages.zsh` (a copy of [`zsh/defaults/welcome-messages.zsh`](zsh/defaults/welcome-messages.zsh)) | No |
| The prompt | `~/.p10k.zsh`: run `p10k configure`. See [docs/POWERLEVEL10K.md](docs/POWERLEVEL10K.md) | No |
| apt packages | [`packages.list`](packages.list) | Yes, in your fork |
| Lines other tools add (nvm, bun, ...) | `~/.zshrc`, below the pc-config block | No |

### Your prompt and welcome messages

The repo only ships generic defaults, in [`zsh/defaults/`](zsh/defaults). The
first time you run `install.sh`, each one is copied into a file of your own that
git doesn't track, and the installer never overwrites it again. So you can
tune your prompt or rewrite your welcome messages and still `git pull` without a
conflict.

If you installed before this change, your `~/.p10k.zsh` was a link into the
repo. Run `./install.sh --skip-apt --skip-ssh` once after pulling: the link
becomes a normal file with the same content, and the old welcome messages link
in `~/.oh-my-zsh/custom` is replaced by a copy in `~/.config/pc-config`. Until
you do, new terminals fall back to the repo's defaults, and may print one
harmless `no such file` line about `welcome-messages.zsh` at start. If
`git pull` refuses because you changed `zsh/.p10k.zsh` or
`zsh/custom/welcome-messages.zsh` in the repo, copy that file somewhere safe
first, then run the installer once and put your version back at `~/.p10k.zsh`
or `~/.config/pc-config/welcome-messages.zsh`.

To get the current defaults back, rename your file and run the installer again.

### Your `~/.zshrc`

`~/.zshrc` is your own file, not a link into the repo. It holds a short block
that loads the repo's settings:

```zsh
# >>> pc-config >>>
export PC_CONFIG_REPO=~/dev/pc-config
source ~/dev/pc-config/zsh/.zshrc
# <<< pc-config <<<
```

Installers that add lines to `~/.zshrc` (nvm, bun, other projects' setup
scripts) write below that block, so their lines stay on your machine and never
show up in `git status` here. Keep the block near the top. Running
`./install.sh` again leaves the file alone, or only updates the block if you
moved the repo.

Older installs made `~/.zshrc` a link to `zsh/.zshrc`. Running the installer
again switches it to the loader file. If other tools had already added lines to
the repo's `zsh/.zshrc`, the installer saves a copy to `~/.zshrc.pre-pc-config`
and tells you. Move the lines you still want into `~/.zshrc` or
`~/.zshrc.local`, then clear them from the repo:

```bash
cd ~/dev/pc-config
./install.sh --skip-apt --skip-ssh
git restore zsh/.zshrc
```

### Starship prompt (optional)

[Starship](https://starship.rs) is an alternative prompt. It is not installed by
`install.sh`, so install it first by following the instructions on its site.
Then add this line to `~/.zshrc.local` and open a new terminal:

```zsh
export USE_STARSHIP=1
```

If the `starship` command isn't found, the line does nothing, and you keep your
usual prompt. The installer links the repo's Starship settings to
`~/.config/starship.toml`, and an existing file there is backed up first. It is
a link into the repo, so edit the repo's copy in your fork
([`config/starship.toml`](config/starship.toml)). It is ignored when the
Dark Night Purple theme below is on.

### Dark Night Purple theme

A two-line violet prompt with git status, a clock, and a startup banner with the
time and a random quote. The right side also shows failures, commands that took
two seconds or more, and background jobs. To use it, add to `~/.zshrc.local`:

```zsh
export PC_CONFIG_THEME=dark-night-purple
# export PC_WELCOME_NAME="Your Name"   # optional
# export PC_WELCOME_HOST="Your Host"   # optional
```

Open a new terminal to see it. It needs only zsh. The matching Windows Terminal
palette is in [windows-terminal/README.md](windows-terminal/README.md).

---

## The `pc` command

| Command | What it does |
| --- | --- |
| `pc help` | Every command, with options and examples |
| `pc start` | Morning check of every repo in `~/dev` (see below) |
| `pc skills` | Your Claude skills list, grouped by stage |
| `pc skills apply` | Dry run: which local Claude Code skills would be turned off |
| `pc skills apply --write` | Save that to `~/.claude/settings.json` (a backup is made first) |
| `pc gstack install` | Install or update gstack's Claude Code skills |

If zsh says `correct 'pc' to 'cp'?`, the command isn't linked yet: run
`bash ~/dev/pc-config/install.sh --cli-only`, then `rehash`.

### `pc start`: morning check of your repos

| Command | What it does |
| --- | --- |
| `pc start` | Fetch every repo in `~/dev`, pull what's safe, show the rest |
| `pc start --no-pull` | Same overview, but never change a repo |
| `pc start --root ~/work` | Look somewhere else (or set `PC_DEV_ROOT`) |

For each repo you get the branch, whether there is anything new on the remote,
and any uncommitted or untracked files. It only pulls when that can't lose
anything: you're on a branch, there are no uncommitted changes, and the pull is
a fast-forward. Repos with local changes, diverged branches, detached HEADs or
fetch errors are listed under **Needs you** and left alone. A folder it isn't
allowed to read is skipped with a warning, and the rest are still checked.

It also tidies branches. A local branch whose PR is merged is deleted, and if
you're on it, you're moved to `main` (which is then pulled). It never deletes a
branch with uncommitted changes or with commits that aren't in the merged PR,
unless those later commits are already on `main` too (for example merged
through a second PR), so merging the branch would change nothing.
If your current branch has an open PR, its link is listed under **PRs to review
and merge**. Squash merges are only recognised with the GitHub CLI (`gh`, run
`gh auth login` once). `--no-pull` also means no branch is deleted.

### `pc skills`: the Claude Code skills you keep

The list is a JSON file. The repo ships a starter list in
[`claude/skills.json`](claude/skills.json); to keep your own, copy it to
`~/.config/pc-config/skills.json` and edit the copy (or point `PC_SKILLS_FILE`
at any file). `pc skills` prints it, says which file to edit, and
`pc skills apply` uses it. If the file has a mistake, the error names the file
and the entry to fix.

- **gstack and standalone skills** (`/office-hours`, `/qa`...) are switched on or
  off one by one through `skillOverrides` in Claude Code's settings.
- **Plugin skills** (`/design:ux-copy`...) can only be switched off with their
  whole plugin, in Claude Code's `/plugin` menu or claude.ai → Settings →
  Capabilities.
- If Claude Code runs on Windows rather than in WSL, point at its folder:
  `pc skills apply --claude-dir /mnt/c/Users/<you>/.claude`.

`pc gstack install` follows [gstack's README](https://github.com/garrytan/gstack):
it clones gstack into `~/.claude/skills/gstack` (or pulls it if it's already
there) and runs its setup for the gstack skills in your list. It checks its
prerequisites first and prints the `apt-get` line if one is missing. Add
`--dry-run` to see the commands first. Then run `pc skills apply --write` to
switch off the gstack skills you don't use.

---

## How to undo it

These commands remove pc-config's `~/.zshrc` and the links into this repo, and
switch your shell back to bash:

```bash
rm ~/.zshrc ~/.local/bin/pc
rm ~/.oh-my-zsh/custom/welcome.zsh ~/.oh-my-zsh/custom/themes/pc-config.zsh-theme
rm ~/.config/starship.toml
chsh -s /bin/bash
```

Then restore your own files if you had any. This lists the
[backups](#backups) the installer made; rename each one back to its name without
`.pre-pc-config`:

```bash
find ~ -maxdepth 5 -name '*.pre-pc-config*' 2>/dev/null
```

Copy over any lines other tools added to the removed
`~/.zshrc` that you still need. `~/.oh-my-zsh`, `~/.ssh` and
`~/.zshrc.local` are left for you to keep or delete.

---

## Security notes

- Private SSH keys are never stored in this repo, and `.gitignore` blocks key
  files, `.env` files and `*.local` files.
- The key `install.sh` creates has **no passphrase**. To add one:
  `ssh-keygen -p -f ~/.ssh/id_ed25519`.
- After a reinstall, restore your old `~/.ssh` backup, or add the new public key
  (`cat ~/.ssh/id_ed25519.pub`) at https://github.com/settings/ssh/new.

---

## Contributing and keeping your fork public-safe

This repo is public, so it guards itself against leaking personal data:

| Command | What it does |
| --- | --- |
| `make test` | Run the tests. The installer's run in a throwaway home folder, so they never touch yours |
| `make check` | Tests plus the public-repo guard (what CI runs) |
| `make hooks` | Run the guard on every commit, on both the files and the message |

`make` comes with `install.sh` (it's in `packages.list`). Without it, install it
with `sudo apt install -y make`, or run what `make hooks` runs:
`git config core.hooksPath .githooks`.

Code blocks in this README are meant to be pasted as they are, so they hold no
`# comments` (zsh can run `#` as a command). `tests/test_readme.py` checks that.

The guard fails on secrets (keys, tokens), real email addresses and home folder
paths with a real user name (Linux, Mac or Windows). It checks three places: what
is in tracked files, the names of those files, and the messages of commits that
aren't on `main` yet. It can't check text typed into GitHub's own merge box, or
the name and email git records as a commit's author. To also catch your own names, put one word per line
in `.public-guard.local` (gitignored). In CI, put the same words, comma
separated, in an Actions secret named `PUBLIC_GUARD_WORDS`. CI also runs
[gitleaks](https://github.com/gitleaks/gitleaks) over the full history.

Rules for changes, for people and AI agents alike, are in [AGENTS.md](AGENTS.md).
In short: keep it generic, keep personal values out of git, and update this
README in the same pull request as the change.

Licensed under [MIT](LICENSE).
