"""Entry point for the `pc` command.

It builds the argument parser from the files in commands/ and runs the command
that was asked for. Run `pc help` for the list; to add one, see
commands/__init__.py.
"""
import argparse
import sys
from typing import List, Optional

from pc_cli.catalog import CatalogError
from pc_cli.commands import COMMANDS, help as help_command
from pc_cli.console import fail, program_name


def build_parser() -> argparse.ArgumentParser:
    """`pc help` and the README test are generated from this parser."""
    parser = argparse.ArgumentParser(prog=program_name(),
                                     description="Helpers for a WSL dev setup.")
    # Used unless a command sets its own `run`: `pc` alone shows the full help.
    parser.set_defaults(run=help_command.run, root_parser=parser)
    commands = parser.add_subparsers(dest="command", metavar="<command>")
    for command in COMMANDS:
        command.register(commands)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except CatalogError as exc:
        return fail(str(exc))


if __name__ == "__main__":
    sys.exit(main())
