"""Guards the one-file-per-command layout in pc_cli/commands/."""
import argparse
import pkgutil
import unittest

from pc_cli import commands
from pc_cli.help import walk
from pc_cli.main import build_parser


class CommandsTest(unittest.TestCase):
    def test_every_command_file_is_registered(self):
        """A new file that nobody added to COMMANDS would be dead code."""
        files = {m.name for m in pkgutil.iter_modules(commands.__path__)}
        registered = {m.__name__.rsplit(".", 1)[-1] for m in commands.COMMANDS}
        self.assertEqual(registered, files)

    def test_each_file_registers_the_command_it_is_named_after(self):
        for module in commands.COMMANDS:
            name = module.__name__.rsplit(".", 1)[-1]
            with self.subTest(name):
                parser = argparse.ArgumentParser()
                module.register(parser.add_subparsers())
                top_level = [i.path[0] for i in walk(parser) if len(i.path) == 1]
                self.assertEqual(top_level, [name])

    def test_every_command_has_something_to_run(self):
        """register() ties a command to its function, so main() needs no list."""
        parser = build_parser()
        for info in walk(parser):
            with self.subTest(command=info.path):
                self.assertTrue(callable(parser.parse_args(list(info.path)).run))


if __name__ == "__main__":
    unittest.main()
