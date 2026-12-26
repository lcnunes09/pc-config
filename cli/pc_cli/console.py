"""What the commands share: common options, the program's name, error output."""
import argparse
import os
import sys
from pathlib import Path


def program_name() -> str:
    # bin/pc sets PC_PROG to the name it was called by,
    # so help and error messages use the name the person actually typed.
    return os.environ.get("PC_PROG", "pc")


def warn(message: str) -> None:
    print(f"{program_name()}: {message}", file=sys.stderr)


def fail(message: str) -> int:
    """Print an error and return the exit code for it: `return fail("...")`."""
    warn(message)
    return 1


def add_no_color(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--no-color", action="store_true", help="plain text output")


def use_color(args: argparse.Namespace) -> bool:
    """Colour only on a real terminal, and never with --no-color."""
    return sys.stdout.isatty() and not getattr(args, "no_color", False)


def add_claude_dir(parser: argparse.ArgumentParser) -> None:
    # CLAUDE_CONFIG_DIR is the variable Claude Code itself uses to relocate it.
    default = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
    parser.add_argument("--claude-dir", type=Path, default=default,
                        help="Claude Code config folder (default: ~/.claude)")
