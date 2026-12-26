"""`pc skills`: show the Claude skills you keep; `apply` turns the others off.

catalog.py reads the list, overrides.py works out what to switch, render.py
builds the text. This file prints it and saves Claude Code's settings.
"""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from pc_cli.catalog import Catalog, catalog_path, load_catalog, user_catalog_path
from pc_cli.console import add_claude_dir, add_no_color, fail, use_color
from pc_cli.help import add_command
from pc_cli.overrides import (
    OverridePlan, find_installed_skills, merge_overrides, plan_overrides)
from pc_cli.render import edit_hint, render_skills


def register(commands) -> None:
    parser = add_command(commands, "skills", "list the kept Claude skills and how to use them",
                         examples=["skills"])
    add_no_color(parser)
    parser.set_defaults(run=run_list)
    subcommands = parser.add_subparsers(dest="skills_command", metavar="<subcommand>")

    apply = add_command(subcommands, "apply",
                        "turn off every local Claude Code skill not in the list",
                        examples=["skills apply", "skills apply --write"])
    apply.add_argument("--write", action="store_true",
                       help="save the change (default is a dry run)")
    add_claude_dir(apply)
    apply.set_defaults(run=run_apply)


def run_list(args: argparse.Namespace) -> int:
    path = catalog_path()
    sys.stdout.write(render_skills(load_catalog(path), color=use_color(args),
                                   hint=edit_hint(path, user_catalog_path())))
    return 0


def run_apply(args: argparse.Namespace) -> int:
    catalog = load_catalog()
    skills_dir = args.claude_dir / "skills"
    plan = plan_overrides(catalog, find_installed_skills(skills_dir))
    _print_plan(skills_dir, catalog, plan)
    if not args.write:
        print("\nDry run. Nothing changed. Add --write to save.")
        return 0
    return _save(args.claude_dir / "settings.json", plan.overrides)


def _print_plan(skills_dir: Path, catalog: Catalog, plan: OverridePlan) -> None:
    def names(state: str) -> str:
        return ", ".join(n for n, s in plan.overrides.items() if s == state) or "-"

    print(f"Skills folder: {skills_dir}")
    print(f"Keep on:  {names('on')}")
    print(f"Turn off: {names('off')}")
    _print_missing(catalog, plan.missing)
    print(f"Plugins to keep enabled (they can't be trimmed skill by skill): "
          f"{', '.join(plan.plugins)}")


def _print_missing(catalog: Catalog, missing: List[str]) -> None:
    """Group missing skills by how to install them, one line per fix."""
    by_hint: Dict[str, List[str]] = {}
    for name in missing:
        skill = catalog.find(name)
        hint = catalog.install_hint(skill) if skill else "check the name"
        by_hint.setdefault(hint, []).append(name)
    for hint, names in by_hint.items():
        print(f"Not installed: {', '.join(names)}  ->  {hint}")


_JSON_KINDS = {list: "a list", str: "text", bool: "true/false",
               int: "a number", float: "a number", type(None): "null"}


def _json_kind(value: object) -> str:
    """Name a JSON value in plain words instead of a Python type name."""
    return _JSON_KINDS.get(type(value), "something else")


def _save(settings_path: Path, overrides: Dict[str, str]) -> int:
    """Add the overrides to Claude Code's settings, keeping a backup."""
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8")) \
            if settings_path.exists() else {}
    except json.JSONDecodeError as exc:
        return fail(f"{settings_path} is not valid JSON ({exc}); not touching it.")
    if not isinstance(settings, dict):
        return fail(f"{settings_path} is not a JSON object (it holds "
                    f"{_json_kind(settings)}); not touching it.")
    if not isinstance(settings.get("skillOverrides", {}), dict):
        return fail(f"{settings_path}: skillOverrides is not a JSON object; "
                    "not touching it.")

    if settings_path.exists():
        backup = settings_path.with_name(
            f"settings.json.bak-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(settings_path, backup)
        print(f"\nBackup: {backup}")
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    merged = merge_overrides(settings, overrides)
    settings_path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {settings_path}. Restart Claude Code to pick it up.")
    return 0
