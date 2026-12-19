"""The README must stay current: every `pc` command is documented in it.

The repo is public, and the README is what a stranger reads first. This test
fails when a command is added to the CLI without a README mention, so docs
can't silently fall behind the code.
"""
import argparse
import unittest
from pathlib import Path

from pc_cli.main import build_parser

README = Path(__file__).resolve().parents[1] / "README.md"


def command_paths(parser, prefix=()):
    """Every command as a tuple of words: ("skills",), ("skills", "apply")..."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                yield prefix + (name,)
                yield from command_paths(sub, prefix + (name,))


class ReadmeTest(unittest.TestCase):
    def test_every_command_is_in_the_readme(self):
        text = README.read_text(encoding="utf-8")
        missing = ["pc " + " ".join(path) for path in command_paths(build_parser())
                   if "pc " + " ".join(path) not in text]
        self.assertEqual(missing, [], "document these commands in README.md")

    def test_readme_says_how_to_fork_and_customise(self):
        text = README.read_text(encoding="utf-8").lower()
        missing = [h for h in ("what it changes on your machine", "make it yours", "undo")
                   if h not in text]
        self.assertEqual(missing, [], "README.md needs these sections")


if __name__ == "__main__":
    unittest.main()
