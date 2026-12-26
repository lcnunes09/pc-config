"""`pc gstack install`: install or update gstack's Claude Code skills.

pc_cli/gstack.py plans the steps; this file runs them.
"""
import argparse
import shutil
import subprocess

from pc_cli.catalog import load_catalog
from pc_cli.console import add_claude_dir, fail, warn
from pc_cli.gstack import (
    Step, gstack_includes, install_steps, is_installed, missing_prerequisites)
from pc_cli.help import add_command


def register(commands) -> None:
    parser = add_command(commands, "gstack", "manage gstack's Claude Code skills",
                         examples=["gstack install"])
    subcommands = parser.add_subparsers(dest="gstack_command", metavar="<subcommand>")
    install = add_command(subcommands, "install",
                          "install gstack, or update it if it's already there",
                          examples=["gstack install --dry-run", "gstack install"])
    install.add_argument("--dry-run", action="store_true",
                         help="print the commands without running them")
    add_claude_dir(install)
    install.set_defaults(run=run_install)


def run_install(args: argparse.Namespace) -> int:
    gstack_dir = args.claude_dir / "skills" / "gstack"
    if gstack_dir.exists() and not is_installed(gstack_dir):
        return fail(f"{gstack_dir} exists but is not a git checkout; "
                    f"move it aside and run this again.")

    missing = missing_prerequisites(shutil.which)
    if missing:
        names = ", ".join(p.name for p in missing)
        fixes = "\n".join(f"  {p.fix()}" for p in missing)
        warn(f"gstack's setup needs tools that aren't installed: {names}. "
             f"Install it first:\n{fixes}")
        if not args.dry_run:
            return 1

    for step in install_steps(gstack_dir, gstack_includes(load_catalog())):
        print(f"==> {step.description}: {step.display()}")
        if args.dry_run or run_step(step) == 0:
            continue
        if not step.optional:
            return fail(f"'{step.description}' failed; stopped here.")
        warn(f"'{step.description}' did not apply; continuing.")

    if args.dry_run:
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
        warn(f"{step.command[0]} not found")
        return 127
