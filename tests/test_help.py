"""Tests for `pc help`: it must cover every registered command and option."""
import argparse
import unittest

from pc_cli.help import add_command, render_help, walk
from pc_cli.main import build_parser


def tiny_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pc", description="Demo.")
    commands = parser.add_subparsers(dest="command")
    top = add_command(commands, "top", "a top command", examples=["top --flag"])
    top.add_argument("--flag", action="store_true", help="a flag")
    nested = top.add_subparsers(dest="sub")
    add_command(nested, "inner", "a nested command")
    return parser


class WalkTest(unittest.TestCase):
    def test_finds_nested_commands_in_order(self):
        paths = [info.path for info in walk(tiny_parser())]
        self.assertEqual(paths, [("top",), ("top", "inner")])

    def test_keeps_summary_options_and_examples(self):
        top = walk(tiny_parser())[0]
        self.assertEqual(top.summary, "a top command")
        self.assertEqual(top.options, [("--flag", "a flag")])
        self.assertEqual(top.examples, ("top --flag",))


class RenderHelpTest(unittest.TestCase):
    def test_examples_use_the_typed_program_name(self):
        out = render_help(tiny_parser(), "sonctka", color=False)
        self.assertIn("sonctka top --flag", out)

    def test_mentions_other_names(self):
        out = render_help(tiny_parser(), "pc", aliases=("pc", "sonctka"), color=False)
        self.assertIn("Also runs as: sonctka.", out)


class RealCliHelpTest(unittest.TestCase):
    """Guards the real CLI: adding a command without help or examples fails here."""

    def setUp(self):
        self.parser = build_parser()
        self.out = render_help(self.parser, "pc", color=False)

    def test_every_registered_command_is_in_help(self):
        for info in walk(self.parser):
            with self.subTest(command=info.path):
                self.assertIn("pc " + " ".join(info.path), self.out)

    def test_every_option_is_in_help(self):
        for info in walk(self.parser):
            for flags, _ in info.options:
                with self.subTest(command=info.path, option=flags):
                    self.assertIn(flags, self.out)

    def test_every_command_has_a_summary_and_an_example(self):
        for info in walk(self.parser):
            with self.subTest(command=info.path):
                self.assertTrue(info.summary)
                self.assertTrue(info.examples, "add examples=[...] in build_parser")

    def test_known_commands_are_listed(self):
        paths = {info.path for info in walk(self.parser)}
        for expected in [("skills",), ("skills", "apply"), ("gstack", "install"),
                         ("start",), ("help",)]:
            self.assertIn(expected, paths)


if __name__ == "__main__":
    unittest.main()
