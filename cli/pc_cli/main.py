"""Entry point for the `pc` command.

Only argument parsing and file/terminal I/O live here. The logic sits in
catalog.py, render.py and overrides.py, so each piece can be tested alone.

    pc skills                 list the skills I keep, grouped by stage
    pc skills apply           show which local skills would be turned off
    pc skills apply --write   save that to ~/.claude/settings.json (with a backup)
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from pc_cli.catalog import CatalogError, load_catalog
from pc_cli.overrides import find_installed_skills, merge_overrides, plan_overrides
from pc_cli.render import render_skills


def default_claude_dir() -> Path:
    # Same variable Claude Code itself uses to relocate its config folder.
    return Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pc", description="Helpers for my PC setup.")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    skills = commands.add_parser("skills", help="list my Claude skills and how to use them")
    skills.add_argument("--no-color", action="store_true", help="plain text output")
    skills_commands = skills.add_subparsers(dest="skills_command", metavar="<subcommand>")

    apply = skills_commands.add_parser(
        "apply", help="turn off every local Claude Code skill not in the list")
    apply.add_argument("--write", action="store_true",
                       help="save the change (default is a dry run)")
    apply.add_argument("--claude-dir", type=Path, default=default_claude_dir(),
                       help="Claude Code config folder (default: ~/.claude)")

    commands.add_parser("help", help="show this help")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "skills" and args.skills_command == "apply":
            return cmd_skills_apply(args.claude_dir, args.write)
        if args.command == "skills":
            color = sys.stdout.isatty() and not args.no_color
            sys.stdout.write(render_skills(load_catalog(), color=color))
            return 0
    except CatalogError as exc:
        print(f"pc: {exc}", file=sys.stderr)
        return 1
    parser.print_help()
    return 0


def cmd_skills_apply(claude_dir: Path, write: bool) -> int:
    plan = plan_overrides(load_catalog(), find_installed_skills(claude_dir / "skills"))
    settings_path = claude_dir / "settings.json"

    turned_off = [name for name, state in plan.overrides.items() if state == "off"]
    print(f"Skills folder: {claude_dir / 'skills'}")
    print(f"Keep on:  {', '.join(n for n, s in plan.overrides.items() if s == 'on') or '-'}")
    print(f"Turn off: {', '.join(turned_off) or '-'}")
    if plan.missing:
        print(f"Not installed here (check the name or install it): {', '.join(plan.missing)}")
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


if __name__ == "__main__":
    sys.exit(main())
