"""Helpers that build real, throwaway git repos for the `start` tests.

We test git logic against real repos (not mocks) because the risky part is how
git itself behaves: what `status` prints, when a fast-forward is refused, etc.
Every repo lives in a temp folder that is deleted after the test.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Isolate the tests from the developer's own ~/.gitconfig, so a personal
# setting (pull.rebase, a commit template, signing...) can't change results.
GIT_TEST_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
}


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(cwd), *args], check=True,
                            capture_output=True, text=True)
    return result.stdout.strip()


def commit(repo: Path, filename: str, content: str = "x") -> None:
    (repo / filename).write_text(content)
    git(repo, "add", filename)
    git(repo, "commit", "-q", "-m", f"add {filename}")


def make_unreadable(test: unittest.TestCase, folder: Path) -> None:
    """Take away every permission on a folder, and give them back afterwards so
    the temp folder can be deleted. Root ignores permissions, so skip there."""
    if os.geteuid() == 0:
        test.skipTest("root can read every folder")
    folder.chmod(0)
    test.addCleanup(folder.chmod, 0o700)


class GitRepoTestCase(unittest.TestCase):
    """Gives each test a temp folder with a 'remote' and a way to clone it."""

    def setUp(self):
        patcher = mock.patch.dict(os.environ, GIT_TEST_ENV)
        patcher.start()
        self.addCleanup(patcher.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.dev = self.tmp / "dev"          # plays the role of ~/dev
        self.dev.mkdir()
        self.remote = self.tmp / "remote.git"
        git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.remote))
        seed = self.clone("seed", parent=self.tmp)
        commit(seed, "README.md", "hello")
        git(seed, "push", "-q", "origin", "main")

    def clone(self, name: str, parent: Path = None) -> Path:
        dest = (parent or self.dev) / name
        git(self.tmp, "clone", "-q", str(self.remote), str(dest))
        return dest

    def push_new_commit(self, filename: str = "new.txt") -> None:
        """Somebody else pushes: the remote moves ahead of our clones."""
        other = self.tmp / "seed"
        git(other, "pull", "-q", "--ff-only")
        commit(other, filename)
        git(other, "push", "-q", "origin", "main")


def start_branch(repo: Path, name: str, filename: str = None) -> None:
    """Create a branch with one commit and push it, like opening a PR."""
    git(repo, "switch", "-q", "-c", name)
    commit(repo, filename or f"{name.replace('/', '-')}.txt")
    git(repo, "push", "-q", "-u", "origin", name)


def squash_merge_on_remote(tmp: Path, branch: str) -> None:
    """What GitHub's 'Squash and merge' does: one new commit on main with the
    branch's changes, then the remote branch is deleted. The branch's own
    commits never land on main, which is why `git branch --merged` misses it."""
    other = tmp / "seed"
    git(other, "switch", "-q", "main")
    git(other, "pull", "-q", "--ff-only")
    git(other, "fetch", "-q", "origin", branch)
    git(other, "merge", "-q", "--squash", "FETCH_HEAD")
    git(other, "commit", "-q", "-m", f"{branch} (squashed)")
    git(other, "push", "-q", "origin", "main")
    git(other, "push", "-q", "origin", "--delete", branch)


def merge_on_remote(tmp: Path, branch: str) -> None:
    """A normal merge commit (or fast-forward), then the remote branch is deleted."""
    other = tmp / "seed"
    git(other, "switch", "-q", "main")
    git(other, "pull", "-q", "--ff-only")
    git(other, "fetch", "-q", "origin", branch)
    git(other, "merge", "-q", "--no-ff", "-m", f"Merge {branch}", "FETCH_HEAD")
    git(other, "push", "-q", "origin", "main")
    git(other, "push", "-q", "origin", "--delete", branch)
