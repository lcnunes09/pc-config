"""The README must stay current: every `pc` command is documented in it.

The repo is public, and the README is what a stranger reads first. This test
fails when a command is added to the CLI without a README mention, so docs
can't silently fall behind the code.
"""
import argparse
import re
import unittest
from pathlib import Path

from pc_cli.main import build_parser

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
# Blocks people copy into a terminal. A ```zsh block is file content to put
# in ~/.zshrc.local, where comments are fine.
PASTE_LANGS = ("bash", "sh", "shell", "console")


def paste_blocks(text):
    """(line number, line) for every line inside a copy-paste shell block."""
    inside = False
    for number, line in enumerate(text.splitlines(), start=1):
        fence = re.match(r"\s*```(\w*)", line)
        if fence:
            inside = not inside and fence.group(1) in PASTE_LANGS
            continue
        if inside:
            yield number, line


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


class PasteBlocksTest(unittest.TestCase):
    """Commands people paste must run in any shell, as pasted.

    Interactive zsh treats `#` as a normal word unless INTERACTIVE_COMMENTS is
    on, so `exec zsh  # reload` runs zsh with "#" as a script and the terminal
    dies. Explanations go in the text around a block, never inside it.
    """

    def test_paste_blocks_hold_no_comments(self):
        for doc in ("README.md", "AGENTS.md"):
            text = (REPO / doc).read_text(encoding="utf-8")
            comments = [f"{doc}:{n}: {line.strip()}" for n, line in paste_blocks(text)
                        if re.search(r"(^|\s)#", line)]
            with self.subTest(doc):
                self.assertEqual(comments, [], "move these explanations out of the block")

    def test_finder_sees_only_paste_blocks(self):
        text = "```bash\nls  # a\n```\n```zsh\n# ok\n```\n"
        self.assertEqual(list(paste_blocks(text)), [(2, "ls  # a")])


if __name__ == "__main__":
    unittest.main()
