"""Entry point for the `pc` command.

Only argument parsing and file/terminal I/O live here. The logic sits in
catalog.py, render.py, overrides.py, repos.py, branches.py, github.py and
render_repos.py, so each
piece can be tested alone.

    pc skills                 list the kept Claude skills, grouped by stage
    pc skills apply           show which local skills would be turned off
    pc skills apply --write   save that to ~/.claude/settings.json (with a backup)
    pc gstack install         install or update gstack's skills in ~/.claude/skills
    pc help                   every command above, with options and examples
    pc start                  fetch the repos in ~/dev, pull what's safe, delete
                              merged branches, flag the rest (open PRs included)
    pc start --no-pull        same overview, but change nothing
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from pc_cli.catalog import CatalogError, catalog_path, load_catalog, user_catalog_path
from pc_cli.git import GitRunner
from pc_cli.github import GhPullRequests
from pc_cli.help import add_command, render_help
from pc_cli.gstack import (
    Step, gstack_includes, install_steps, is_installed, missing_prerequisites)
from pc_cli.overrides import find_installed_skills, merge_overrides, plan_overrides
from pc_cli.render import edit_hint, render_skills
from pc_cli.render_repos import render_repos
from pc_cli.repos import DEFAULT_DEPTH, find_repos, sync_all


def default_claude_dir() -> Path:
    # Same variable Claude Code itself uses to relocate its config folder.
    return Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))


def default_dev_root() -> Path:
    # Where your repos live. Override with PC_DEV_ROOT or --root.
    return Path(os.environ.get("PC_DEV_ROOT", Path.home() / "dev"))


# Names the CLI is installed under. Add a personal alias in ~/.zshrc.local
# (alias myname=pc) rather than here, so the repo stays generic.
PROGRAM_NAMES = ("pc",)


def program_name() -> str:
    # bin/pc sets PC_PROG to the name it was called by,
    # so help and error messages use the name the person actually typed.
    return os.environ.get("PC_PROG", "pc")


def build_parser() -> argparse.ArgumentParser:
    """Every command is registered here, once. `pc help` is generated from it."""
    parser = argparse.ArgumentParser(prog=program_name(),
                                     description="Helpers for a WSL dev setup.")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    skills = add_command(commands, "skills", "list the kept Claude skills and how to use them",
                         examples=["skills"])
    skills.add_argument("--no-color", action="store_true", help="plain text output")
    skills_commands = skills.add_subparsers(dest="skills_command", metavar="<subcommand>")

    apply = add_command(skills_commands, "apply",
                        "turn off every local Claude Code skill not in the list",
                        examples=["skills apply", "skills apply --write"])
    apply.add_argument("--write", action="store_true",
                       help="save the change (default is a dry run)")
    apply.add_argument("--claude-dir", type=Path, default=default_claude_dir(),
                       help="Claude Code config folder (default: ~/.claude)")

    gstack = add_command(commands, "gstack", "manage gstack's Claude Code skills",
                         examples=["gstack install"])
    gstack_commands = gstack.add_subparsers(dest="gstack_command", metavar="<subcommand>")
    gstack_install = add_command(gstack_commands, "install",
                                 "install gstack, or update it if it's already there",
                                 examples=["gstack install --dry-run", "gstack install"])
    gstack_install.add_argument("--dry-run", action="store_true",
                                help="print the commands without running them")
    gstack_install.add_argument("--claude-dir", type=Path, default=default_claude_dir(),
                                help="Claude Code config folder (default: ~/.claude)")

    start = add_command(commands, "start",
                        "overview of your local repos: pulls new commits and deletes "
                        "merged branches when safe, flags open PRs",
                        examples=["start", "start --no-pull", "start --root ~/code"])
    start.add_argument("--root", type=Path, default=default_dev_root(),
                       help="folder with your repos (default: ~/dev, or $PC_DEV_ROOT)")
    start.add_argument("--depth", type=int, default=DEFAULT_DEPTH,
                       help=f"how many folder levels to look for repos "
                            f"(default: {DEFAULT_DEPTH})")
    start.add_argument("--no-pull", action="store_true",
                       help="fetch and report only; no pulls, no branch deletions")
    start.add_argument("--no-color", action="store_true", help="plain text output")

    help_cmd = add_command(commands, "help", "show every command with examples",
                           examples=["help"])
    help_cmd.add_argument("--no-color", action="store_true", help="plain text output")
    return parser


def print_full_help(parser: argparse.ArgumentParser, no_color: bool = False) -> None:
    color = sys.stdout.isatty() and not no_color
    sys.stdout.write(render_help(parser, program_name(), aliases=PROGRAM_NAMES, color=color))


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "skills" and args.skills_command == "apply":
            return cmd_skills_apply(args.claude_dir, args.write)
        if args.command == "gstack" and args.gstack_command == "install":
            return cmd_gstack_install(args.claude_dir, args.dry_run)
        if args.command == "start":
            return cmd_start(args.root, args.depth, pull=not args.no_pull,
                             color=sys.stdout.isatty() and not args.no_color)
        if args.command == "skills":
            color = sys.stdout.isatty() and not args.no_color
            path = catalog_path()
            sys.stdout.write(render_skills(load_catalog(path), color=color,
                                           hint=edit_hint(path, user_catalog_path())))
            return 0
    except CatalogError as exc:
        print(f"pc: {exc}", file=sys.stderr)
        return 1
    print_full_help(parser, getattr(args, "no_color", False))
    return 0


def cmd_start(root: Path, depth: int, pull: bool, color: bool) -> int:
    root = root.expanduser()
    if not os.path.isdir(root):     # unlike Path.is_dir(), never raises
        print(f"{program_name()}: {root} is not a folder. "
              f"Use --root or set PC_DEV_ROOT.", file=sys.stderr)
        return 1
    unreadable: Dict[Path, OSError] = {}
    repos = find_repos(root, depth, unreadable.__setitem__)
    if root in unreadable:
        print(f"{program_name()}: can't read {root} ({unreadable[root].strerror})",
              file=sys.stderr)
        return 1
    for folder, error in unreadable.items():
        print(f"{program_name()}: skipped {folder} ({error.strerror})", file=sys.stderr)
    if repos:
        print(f"Fetching {len(repos)} repos...", file=sys.stderr)
    prs = GhPullRequests()
    reports = sync_all(repos, GitRunner(), pull=pull, prs=prs)
    sys.stdout.write(render_repos(reports, root, color=color,
                                  gh_available=prs.available()))
    return 0


def cmd_skills_apply(claude_dir: Path, write: bool) -> int:
    catalog = load_catalog()
    plan = plan_overrides(catalog, find_installed_skills(claude_dir / "skills"))
    settings_path = claude_dir / "settings.json"

    turned_off = [name for name, state in plan.overrides.items() if state == "off"]
    print(f"Skills folder: {claude_dir / 'skills'}")
    print(f"Keep on:  {', '.join(n for n, s in plan.overrides.items() if s == 'on') or '-'}")
    print(f"Turn off: {', '.join(turned_off) or '-'}")
    _print_missing(catalog, plan.missing)
    print(f"Plugins to keep enabled (they can't be trimmed skill by skill): "
          f"{', '.join(plan.plugins)}")

    if not write:
        print("\nDry run. Nothing changed. Add --write to save.")
        return 0

    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8")) \
            if settings_path.exists() else {}
    except json.JSONDecodeError as exc:
        print(f"pc: {settings_path} is not valid JSON ({exc}); not touching it.",
              file=sys.stderr)
        return 1

    if settings_path.exists():
        backup = settings_path.with_name(
            f"settings.json.bak-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(settings_path, backup)
        print(f"\nBackup: {backup}")
    claude_dir.mkdir(parents=True, exist_ok=True)
    merged = merge_overrides(settings, plan.overrides)
    settings_path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {settings_path}. Restart Claude Code to pick it up.")
    return 0


def _print_missing(catalog, missing: List[str]) -> None:
    """Group missing skills by how to install them, one line per fix."""
    by_hint = {}
    for name in missing:
        skill = catalog.find(name)
        hint = catalog.install_hint(skill) if skill else "check the name"
        by_hint.setdefault(hint, []).append(name)
    for hint, names in by_hint.items():
        print(f"Not installed: {', '.join(names)}  ->  {hint}")


def cmd_gstack_install(claude_dir: Path, dry_run: bool) -> int:
    gstack_dir = claude_dir / "skills" / "gstack"
    if gstack_dir.exists() and not is_installed(gstack_dir):
        print(f"{program_name()}: {gstack_dir} exists but is not a git checkout; "
              f"move it aside and run this again.", file=sys.stderr)
        return 1

    missing = missing_prerequisites(shutil.which)
    if missing:
        names = ", ".join(p.name for p in missing)
        fixes = "\n".join(f"  {p.fix()}" for p in missing)
        print(f"{program_name()}: gstack's setup needs tools that aren't installed: {names}. "
              f"Install it first:\n{fixes}", file=sys.stderr)
        if not dry_run:
            return 1

    steps = install_steps(gstack_dir, gstack_includes(load_catalog()))
    for step in steps:
        print(f"==> {step.description}: {step.display()}")
        if dry_run:
            continue
        if run_step(step) != 0:
            if step.optional:
                print(f"{program_name()}: '{step.description}' did not apply; "
                      f"continuing.", file=sys.stderr)
                continue
            print(f"{program_name()}: '{step.description}' failed; stopped here.",
                  file=sys.stderr)
            return 1

    if dry_run:
        print("\nDry run. Nothing ran.")
    else:
        print("\ngstack is ready. Now turn off the gstack skills you don't use:"
              "\n  pc skills apply --write")
    return 0


def run_step(step: Step) -> int:
    """Run one command with its output shown live; return its exit code.

    The command is a list, never a shell string, so nothing in it is
    interpreted by a shell. Kept tiny so tests can replace it.
    """
    try:
        return subprocess.run(step.command, cwd=step.cwd, check=False).returncode
    except FileNotFoundError:
        print(f"{program_name()}: {step.command[0]} not found", file=sys.stderr)
        return 127


if __name__ == "__main__":
    sys.exit(main())
