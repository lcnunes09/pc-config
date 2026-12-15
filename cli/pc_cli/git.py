"""The one place that runs the `git` program.

Why a class instead of calling subprocess everywhere:
  * Safety rules live in one spot: arguments are passed as a list (never through
    a shell, so a folder name like `x; rm -rf ~` is just a folder name), git may
    never stop to ask for a password, and every call has a time limit.
  * Code that needs git receives a GitRunner (dependency injection), so tests
    can point it at temp repos and nothing else has to know how git is started.
"""
import os
import subprocess
from pathlib import Path
from typing import Dict


class GitError(Exception):
    """git failed, timed out, or is not installed. The message is user-facing."""


class GitRunner:
    def __init__(self, timeout: float = 60.0, executable: str = "git"):
        self.timeout = timeout
        self.executable = executable

    def run(self, repo: Path, *args: str) -> str:
        """Run `git -C <repo> <args>` and return its output, or raise GitError."""
        command = [self.executable, "-C", str(repo), *args]
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=self.timeout,
                stdin=subprocess.DEVNULL, env=self._env(), check=False)
        except subprocess.TimeoutExpired:
            raise GitError(f"git {args[0]} timed out after {self.timeout:g}s") from None
        except FileNotFoundError:
            raise GitError("git is not installed") from None
        if result.returncode != 0:
            raise GitError(_first_line(result.stderr) or f"git {args[0]} failed")
        return result.stdout

    @staticmethod
    def _env() -> Dict[str, str]:
        env = dict(os.environ)
        # Fail instead of hanging on a username/password prompt for HTTPS remotes.
        env["GIT_TERMINAL_PROMPT"] = "0"
        # Parse-able output no matter what language the machine is set to.
        env["LC_ALL"] = "C"
        return env


def _first_line(text: str) -> str:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    # git usually puts the useful part last ("fatal: could not read ...").
    return lines[-1] if lines else ""
