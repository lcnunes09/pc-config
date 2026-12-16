"""The one place that starts outside programs (`git`, and `gh` for GitHub).

Why a class instead of calling subprocess everywhere:
  * Safety rules live in one spot: arguments are passed as a list (never through
    a shell, so a folder name like `x; rm -rf ~` is just a folder name), the
    program may never stop to ask for a password, and every call has a time limit.
  * Code that needs git receives a GitRunner (dependency injection), so tests
    can point it at temp repos and nothing else has to know how git is started.

CommandRunner holds those rules; GitRunner and GhRunner (in github.py) only add
what is specific to their program.
"""
import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional


class CommandError(Exception):
    """The program failed, timed out, or is not installed. User-facing message."""


class GitError(CommandError):
    pass


class CommandRunner:
    error = CommandError
    env_overrides: Dict[str, str] = {}

    def __init__(self, executable: str, timeout: float = 60.0):
        self.executable = executable
        self.timeout = timeout

    def _run(self, args: List[str], cwd: Optional[Path] = None) -> str:
        name = os.path.basename(self.executable)
        try:
            result = subprocess.run(
                [self.executable, *args], cwd=cwd, capture_output=True, text=True,
                timeout=self.timeout, stdin=subprocess.DEVNULL, env=self._env(),
                check=False)
        except subprocess.TimeoutExpired:
            raise self.error(f"{name} timed out after {self.timeout:g}s") from None
        except (FileNotFoundError, PermissionError):
            raise self.error(f"{name} is not installed") from None
        if result.returncode != 0:
            raise self.error(_first_line(result.stderr) or f"{name} failed")
        return result.stdout

    def _env(self) -> Dict[str, str]:
        env = dict(os.environ)
        env.update(self.env_overrides)
        return env


class GitRunner(CommandRunner):
    error = GitError
    env_overrides = {
        # Fail instead of hanging on a username/password prompt for HTTPS remotes.
        "GIT_TERMINAL_PROMPT": "0",
        # Parse-able output no matter what language the machine is set to.
        "LC_ALL": "C",
    }

    def __init__(self, timeout: float = 60.0, executable: str = "git"):
        super().__init__(executable, timeout)

    def run(self, repo: Path, *args: str) -> str:
        """Run `git -C <repo> <args>` and return its output, or raise GitError."""
        return self._run(["-C", str(repo), *args])

    def succeeds(self, repo: Path, *args: str) -> bool:
        """For yes/no git questions answered by the exit code (e.g. is-ancestor)."""
        try:
            self.run(repo, *args)
            return True
        except GitError:
            return False


def _first_line(text: str) -> str:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    # git usually puts the useful part last ("fatal: could not read ...").
    return lines[-1] if lines else ""
