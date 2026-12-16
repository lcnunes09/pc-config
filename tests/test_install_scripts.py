"""Tests for the shell installers: install.sh and scripts/setup-ssh.sh.

These run the real bash code against real throwaway folders and git repos.
Nothing touches the network or the developer's own home folder: every test
gets a fake $HOME inside a temp directory, and the "upstream" repos that
install.sh downloads are local git repos reached through file:// URLs.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gitfixtures import GIT_TEST_ENV, commit, git

REPO = Path(__file__).resolve().parent.parent
INSTALL_SH = REPO / "install.sh"
SETUP_SSH = REPO / "scripts" / "setup-ssh.sh"


def bash(script: str, env: dict, *args: str) -> subprocess.CompletedProcess:
    """Run a bash snippet with a list of arguments (no shell=True, no quoting games)."""
    return subprocess.run(["bash", "-c", script, "bash", *args], env=env,
                          capture_output=True, text=True, stdin=subprocess.DEVNULL)


class ShellTestCase(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, GIT_TEST_ENV)
        patcher.start()
        self.addCleanup(patcher.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.env = {**os.environ, "HOME": str(self.home)}


class InstallShIsSourceableTest(ShellTestCase):
    def test_sourcing_does_not_run_the_installer(self):
        """Tests (and other scripts) must be able to load the functions safely."""
        result = bash('source "$1"; declare -F install_pinned_source', self.env, str(INSTALL_SH))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("pc-config installer", result.stdout)

    def test_every_zsh_source_is_pinned_to_a_full_commit(self):
        """A branch name or short hash would let upstream change what we install."""
        result = bash('source "$1"; printf "%s\\n" "${ZSH_SOURCES[@]}"', self.env, str(INSTALL_SH))
        lines = result.stdout.split("\n")[:-1]
        self.assertEqual(len(lines), 4, result.stderr)
        for line in lines:
            url, revision, destination = line.split()
            self.assertTrue(url.startswith("https://github.com/"), url)
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            self.assertTrue(destination == "ZSH" or destination.startswith("ZSH_CUSTOM/"), destination)


class InstallPinnedSourceTest(ShellTestCase):
    """install_pinned_source URL REVISION DEST: download exactly one commit."""

    def setUp(self):
        super().setUp()
        self.upstream = self.tmp / "upstream"
        git(self.tmp, "init", "-q", "-b", "main", str(self.upstream))
        commit(self.upstream, "theme.zsh", "v1")
        self.v1 = git(self.upstream, "rev-parse", "HEAD")
        commit(self.upstream, "theme.zsh", "v2")
        self.v2 = git(self.upstream, "rev-parse", "HEAD")
        # Shallow-fetching one exact commit needs this on a plain local repo
        # (GitHub allows it by default).
        git(self.upstream, "config", "uploadpack.allowAnySHA1InWant", "true")
        self.url = self.upstream.as_uri()
        self.dest = self.home / ".oh-my-zsh" / "custom" / "themes" / "demo"

    def install(self, revision: str) -> subprocess.CompletedProcess:
        return bash('source "$1"; install_pinned_source "$2" "$3" "$4"', self.env,
                    str(INSTALL_SH), self.url, revision, str(self.dest))

    def test_installs_the_pinned_commit_not_the_latest(self):
        result = self.install(self.v1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.dest / "theme.zsh").read_text(), "v1")
        self.assertEqual(git(self.dest, "rev-parse", "HEAD"), self.v1)

    def test_leaves_an_existing_install_alone(self):
        self.dest.mkdir(parents=True)
        (self.dest / "mine.zsh").write_text("my edits")
        result = self.install(self.v1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["mine.zsh"])

    def test_install_oh_my_zsh_puts_each_source_in_its_folder(self):
        """ZSH means ~/.oh-my-zsh and ZSH_CUSTOM means its custom/ folder."""
        script = ('source "$1"; ZSH_SOURCES=("$2 $3 ZSH" "$2 $3 ZSH_CUSTOM/themes/demo");'
                  ' install_oh_my_zsh')
        result = bash(script, self.env, str(INSTALL_SH), self.url, self.v2)
        self.assertEqual(result.returncode, 0, result.stderr)
        for folder in (self.home / ".oh-my-zsh", self.home / ".oh-my-zsh/custom/themes/demo"):
            self.assertEqual(git(folder, "rev-parse", "HEAD"), self.v2)

    def test_unknown_commit_fails_and_leaves_nothing_behind(self):
        """A half-finished download must not look like a finished install next run."""
        result = self.install("0" * 40)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.dest.exists())
        self.assertEqual(list(self.dest.parent.iterdir()), [])


class SetupSshTest(ShellTestCase):
    def setUp(self):
        super().setUp()
        self.env["SSH_KEY_EMAIL"] = "test@example.com"
        self.key = self.home / ".ssh" / "id_ed25519"

    def run_setup(self) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(SETUP_SSH)], env=self.env, capture_output=True,
                              text=True, stdin=subprocess.DEVNULL)

    def test_empty_passphrase_only_when_explicitly_allowed(self):
        self.env["SSH_ALLOW_EMPTY_PASSPHRASE"] = "1"
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        self.assertEqual(Path(f"{self.key}.pub").stat().st_mode & 0o777, 0o644)
        self.assertIn("test@example.com", Path(f"{self.key}.pub").read_text())
        # The temporary staging folder is cleaned up.
        self.assertEqual(sorted(p.name for p in self.key.parent.iterdir()),
                         ["config", "id_ed25519", "id_ed25519.pub"])

    def test_without_a_terminal_no_unprotected_key_is_created(self):
        """By default ssh-keygen asks for a passphrase; with no one to answer, stop cleanly."""
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.key.exists())
        self.assertEqual(sorted(p.name for p in self.key.parent.iterdir()), ["config"])

    def test_existing_key_is_never_replaced(self):
        self.key.parent.mkdir(mode=0o700)
        self.key.write_text("existing")
        Path(f"{self.key}.pub").write_text("existing pub")
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.key.read_text(), "existing")


if __name__ == "__main__":
    unittest.main()
