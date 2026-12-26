"""A throwaway machine for running the real install.sh.

The installer talks to the outside world through a handful of commands (sudo,
curl, git clone, chsh, ssh-keygen). Each one is replaced by a small stub, first
on PATH, that writes down how it was called. Everything else is real: the
script, the files and the links. So a test run needs no network and no password,
and can't touch the machine it runs on.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from gitfixtures import GIT_TEST_ENV

REPO = Path(__file__).resolve().parents[1]

RECORD = 'echo "$(basename "$0") $*" >>"$STUB_LOG"\n'
STUBS = {
    "sudo": RECORD,
    "chsh": RECORD,
    "zsh": RECORD,
    # `getent passwd <user>`: an account whose shell is $FAKE_LOGIN_SHELL. The
    # name asked for goes to a separate file, so it can be checked without
    # counting as a call that changes the machine.
    "getent": 'echo "$2" >>"$STUB_LOG.users"\n'
              'echo "tester:x:1000:1000::$HOME:$FAKE_LOGIN_SHELL"\n',
    # Stands in for downloading Oh My Zsh: prints a script that creates its folder.
    "curl": RECORD + "echo 'mkdir -p \"$HOME/.oh-my-zsh/custom\"'\n",
    # Only `git clone` needs the network. Any other git command is the real one.
    "git": 'if [[ "$1" != clone ]]; then exec "$REAL_GIT" "$@"; fi\n'
           + RECORD + 'mkdir -p "${@: -1}"\n',
    "ssh-keygen": RECORD + 'while [[ "$1" != -f ]]; do shift; done\n'
                           'echo private >"$2"; echo public >"$2.pub"\n',
}


class InstallerTestCase(unittest.TestCase):
    """Gives each test an empty home folder and its own copy of the repo."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.custom = self.home / ".oh-my-zsh" / "custom"
        self.repo = self.copy_repo("pc-config")
        self.stub_log = self.tmp / "calls.log"
        self.stubs = self.tmp / "stubs"
        self.stubs.mkdir()
        for name, body in STUBS.items():
            stub = self.stubs / name
            stub.write_text("#!/usr/bin/env bash\n" + body)
            stub.chmod(0o755)

    def copy_repo(self, name):
        """A copy, because the installer runs chmod on files in its own repo."""
        dest = self.tmp / name
        shutil.copytree(REPO, dest, ignore=shutil.ignore_patterns(".git", "*.local", "__pycache__"))
        return dest

    def install(self, *args, repo=None, check=True, **env):
        """Run install.sh. The environment is built from nothing, so settings
        on the developer's machine (like ZSH_CUSTOM) can't change results.
        Pass a setting as None to leave it out, for example USER=None."""
        settings = {**GIT_TEST_ENV,
                    "HOME": str(self.home), "USER": "tester",
                    "PATH": f"{self.stubs}:{os.environ['PATH']}",
                    "REAL_GIT": shutil.which("git"), "STUB_LOG": str(self.stub_log),
                    "FAKE_LOGIN_SHELL": "/bin/bash",
                    "PC_WELCOME_NAME": "Tester", "SSH_KEY_EMAIL": "you@example.com", **env}
        result = subprocess.run(
            ["bash", str((repo or self.repo) / "install.sh"), *args],
            env={k: v for k, v in settings.items() if v is not None},
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        if check:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def calls(self, command):
        """How a stubbed command was called, one string per call."""
        lines = self.stub_log.read_text().splitlines() if self.stub_log.exists() else []
        return [line for line in lines if line.split()[0] == command]

    def backups(self):
        """Every backup the installer made, as paths relative to home."""
        return sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*.pre-pc-config*"))

    def snapshot(self):
        """Every path in home with its link target or content."""
        def state(path):
            if path.is_symlink():
                return f"-> {os.readlink(path)}"
            return path.read_text() if path.is_file() else "folder"
        return {str(p.relative_to(self.home)): state(p) for p in self.home.rglob("*")}
