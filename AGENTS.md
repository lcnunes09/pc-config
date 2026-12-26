# Instructions for AI agents (and humans) working on pc-config

Claude Code, Codex, Cursor and other agents read this file at the start of every
session. `CLAUDE.md` only imports it, so the rules live in one place.

## This repo is public and meant to be forked

Anyone can read it, and people copy it as the starting point for their own
setup. Treat every commit as published forever: deleting a file later does not
remove it from history, forks or closed pull requests.

## Rules

1. **Nothing personal in tracked files, file names or commit messages.**
   No real names, email addresses, machine names, usernames, home folder paths,
   account or project IDs, tokens, or lists of the owner's own repos, tools or
   habits. Use placeholders such as `you@example.com`, `~`, `$HOME`, `<you>`.
2. **Personal values live outside git.** Put them in a gitignored file:
   `~/.zshrc.local` for shell settings, `~/.config/pc-config/` for `pc`
   settings, or any `*.local` file. When you add a setting, ship a tracked
   example next to it (like `zsh/.zshrc.local.example`) and read the personal
   file first when it exists.
3. **Defaults must work for a stranger** on a fresh Ubuntu (WSL or native).
   Don't hard-code a folder layout, host name or account. Make it a flag or an
   environment variable with a sensible default.
4. **Keep the README current in the same change.** Anything a user would notice
   (a new command, option, setting, file the installer touches, or anything it
   changes on their machine) updates `README.md` in the same pull request.
   `tests/test_readme.py` fails if a `pc` command is missing from it.
5. **Run `make check` before opening a PR.** It runs the tests and the
   public-repo guard. Never weaken, skip or delete a guard or a test to get CI
   green, and never commit with `--no-verify`. If the guard flags a deliberate
   example, add `public-guard: allow` to that line and say why in the PR.
6. **Don't revive dropped work.** Work the owner removed for privacy reasons
   stays removed unless they ask for it again.

## How the code is built

- `bin/pc` runs the Python package in `cli/pc_cli/`. Each module has one job
  (catalog, rendering, git, GitHub, ...). Keep it that way.
- Each `pc` command is one file in `cli/pc_cli/commands/`: its options, and the
  input and output. The rules it applies live in the modules above. To add a
  command, create its file and add it to `COMMANDS` in `commands/__init__.py`;
  `main.py` never names a command.
- Test first: write a failing test in `tests/`, then the code. Git logic is
  tested on real temporary repos (`tests/gitfixtures.py`), not mocks.
- Never call a shell with `shell=True`; pass commands as lists.
- Never link a file other tools write to (like `~/.zshrc`) into the repo:
  their lines would land in tracked files. `~/.zshrc` is the user's own file
  that loads `zsh/.zshrc` (`scripts/setup-zshrc.sh`); do the same for any new
  dotfile that installers append to.
- Shell scripts start with `set -euo pipefail` and must be safe to re-run.
- Explain the why in commit messages and PR descriptions, in plain language.

## Useful commands

- `make check`: tests plus the public-repo guard (what CI runs, minus gitleaks).
- `make hooks`: install the git hooks (they check files and commit messages).

## Writing docs

Commands that people copy into a terminal go in a ```` ```bash ```` block with
no `# comments`, not even on a line of their own: zsh without
INTERACTIVE_COMMENTS runs `#` as a word, so `exec zsh  # reload` kills the
terminal. Explain commands in the text or a table outside the block.
`tests/test_readme.py` enforces this for README.md and AGENTS.md.
