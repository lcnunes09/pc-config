"""`pc help`: every command, subcommand and option, built from the parser.

Nothing here lists commands by hand. It walks the argparse tree that
main.build_parser() registers, so a new command shows up in `pc help`
automatically, with the same one-line help text it was registered with.
The only extra per command is its examples, attached where the command is
registered (see `add_command`).

argparse has no public API for walking its subcommands, so `_walk` reads two
of its attributes (`_actions` and `choices`). They have been stable for many
Python versions, and the tests would catch a change.
"""
import argparse
from dataclasses import dataclass
from typing import Iterator, List, Sequence, Tuple

from pc_cli.style import Style

EXAMPLES_ATTR = "pc_examples"


@dataclass(frozen=True)
class CommandInfo:
    path: Tuple[str, ...]          # ("skills", "apply")
    summary: str                   # the help= text it was registered with
    options: List[Tuple[str, str]]  # ("--write", "save the change ...")
    examples: Sequence[str]        # arguments only, e.g. "skills apply --write"


def add_command(subparsers, name: str, summary: str,
                examples: Sequence[str] = ()) -> argparse.ArgumentParser:
    """Register a subcommand together with its examples for `pc help`."""
    parser = subparsers.add_parser(name, help=summary, description=summary)
    setattr(parser, EXAMPLES_ATTR, tuple(examples))
    return parser


def walk(parser: argparse.ArgumentParser) -> List[CommandInfo]:
    return list(_walk(parser, ()))


def _walk(parser: argparse.ArgumentParser, path: Tuple[str, ...]) -> Iterator[CommandInfo]:
    for action in parser._actions:
        if not isinstance(action, argparse._SubParsersAction):
            continue
        summaries = {a.dest: a.help or "" for a in action._choices_actions}
        for name, sub in action.choices.items():
            sub_path = path + (name,)
            yield CommandInfo(
                path=sub_path,
                summary=summaries.get(name, ""),
                options=_options(sub),
                examples=getattr(sub, EXAMPLES_ATTR, ()),
            )
            yield from _walk(sub, sub_path)


def _options(parser: argparse.ArgumentParser) -> List[Tuple[str, str]]:
    return [(", ".join(a.option_strings), a.help or "")
            for a in parser._actions
            if a.option_strings and not isinstance(a, argparse._HelpAction)]


def render_help(parser: argparse.ArgumentParser, prog: str,
                aliases: Sequence[str] = (), color: bool = True) -> str:
    style = Style(color)
    other_names = [a for a in aliases if a != prog]
    also = f" Also runs as: {', '.join(other_names)}." if other_names else ""
    lines = [style.paint("bold", f"{prog}: {parser.description}{also}"), ""]

    for info in walk(parser):
        command = " ".join((prog,) + info.path)
        lines.append(f"  {style.paint('cyan', command)}")
        lines.append(f"      {info.summary}")
        for flags, text in info.options:
            lines.append(f"      {style.paint('dim', flags)}  {text}")
        for example in info.examples:
            lines.append(f"      {style.paint('dim', 'e.g.')} {prog} {example}")
        lines.append("")

    lines.append(style.paint("dim", f"Details for one command: {prog} <command> --help"))
    return "\n".join(lines) + "\n"
