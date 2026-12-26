"""The `pc` commands, one file each.

To add a command, create commands/<name>.py with a register(commands) function
and add the module to COMMANDS. register() does two things:

  * adds the command and its options with help.add_command, which is also
    where `pc help` gets its text from;
  * calls set_defaults(run=...) with the function that carries it out. It takes
    the parsed arguments and returns the exit code.

main.py never names a command: it registers everything in COMMANDS and calls
whatever `run` the arguments picked. The order here is the order in `pc help`.
"""
from pc_cli.commands import gstack, help, skills, start

COMMANDS = (skills, gstack, start, help)
