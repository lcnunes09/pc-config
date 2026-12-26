"""`pc help`: every command, with options and examples.

pc_cli/help.py builds the text. This is also what runs when no command, or only
half of one (`pc gstack`), was typed.
"""
import argparse
import sys

from pc_cli.console import add_no_color, program_name, use_color
from pc_cli.help import add_command, render_help

# Names the CLI is installed under. Add a personal alias in ~/.zshrc.local
# (alias myname=pc) rather than here, so the repo stays generic.
PROGRAM_NAMES = ("pc",)


def register(commands) -> None:
    parser = add_command(commands, "help", "show every command with examples",
                         examples=["help"])
    add_no_color(parser)
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    sys.stdout.write(render_help(args.root_parser, program_name(), aliases=PROGRAM_NAMES,
                                 color=use_color(args)))
    return 0
