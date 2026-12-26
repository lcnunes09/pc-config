"""install.sh, run from start to end in a throwaway home folder.

~/.zshrc has its own rules and its own tests, in test_zshrc_loader.py.
"""
import os
import subprocess
import unittest
from pathlib import Path

from installerfixtures import InstallerTestCase

# Every link the installer makes: path in home -> file in the repo.
LINKS = {
    ".config/starship.toml": "config/starship.toml",
    ".oh-my-zsh/custom/welcome.zsh": "zsh/custom/welcome.zsh",
    ".oh-my-zsh/custom/themes/pc-config.zsh-theme": "zsh/custom/themes/pc-config.zsh-theme",
    ".local/bin/pc": "bin/pc",
}


class LinkAssertions(InstallerTestCase):
    def assert_linked(self, dest, repo=None):
        path = self.home / dest
        self.assertTrue(path.is_symlink(), f"{dest} should be a link")
        self.assertEqual(os.readlink(path), str((repo or self.repo) / LINKS[dest]))

    def put(self, dest, text="mine\n"):
        path = self.home / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path


class FreshInstallTest(LinkAssertions):
    def test_links_every_file_and_makes_no_backups(self):
        self.install()
        for dest in LINKS:
            with self.subTest(dest):
                self.assert_linked(dest)
        self.assertEqual(self.backups(), [])

    def test_creates_the_personal_files(self):
        self.install()
        self.assertIn(f"source {self.repo}/zsh/.zshrc", (self.home / ".zshrc").read_text())
        self.assertIn('export PC_WELCOME_NAME="Tester"', (self.home / ".zshrc.local").read_text())

    def test_downloads_oh_my_zsh_the_prompt_and_the_plugins(self):
        self.install()
        self.assertEqual(len(self.calls("curl")), 1)
        for folder in ("themes/powerlevel10k", "plugins/zsh-autosuggestions",
                       "plugins/zsh-syntax-highlighting"):
            with self.subTest(folder):
                self.assertTrue((self.custom / folder).is_dir())

    def test_installs_every_listed_package(self):
        self.install()
        wanted = (self.repo / "packages.list").read_text().split()
        [install_call] = [c for c in self.calls("sudo") if " install " in c]
        self.assertEqual([p for p in wanted if p not in install_call.split()], [])

    def test_sets_zsh_as_the_default_shell(self):
        self.install()
        self.assertEqual(self.calls("chsh"), [f"chsh -s {self.stubs}/zsh"])

    def test_sets_up_ssh(self):
        self.install()
        ssh = self.home / ".ssh"
        self.assertEqual((ssh / "config").read_text(), (self.repo / "ssh/config").read_text())
        self.assertTrue((ssh / "id_ed25519").exists())
        self.assertEqual(ssh.stat().st_mode & 0o777, 0o700)


class OptionsTest(LinkAssertions):
    def test_skip_apt_never_asks_for_sudo(self):
        self.install("--skip-apt")
        self.assertEqual(self.calls("sudo"), [])

    def test_skip_ssh_leaves_ssh_alone(self):
        self.install("--skip-ssh")
        self.assertFalse((self.home / ".ssh").exists())

    def test_cli_only_links_the_command_and_nothing_else(self):
        self.install("--cli-only")
        self.assert_linked(".local/bin/pc")
        self.assertEqual(sorted(self.snapshot()), [".local", ".local/bin", ".local/bin/pc"])

    def test_unknown_option_stops_before_changing_anything(self):
        result = self.install("--nope", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--nope", result.stderr)
        self.assertEqual(self.snapshot(), {})

    def test_zsh_custom_folder_is_respected(self):
        elsewhere = self.tmp / "my-zsh-custom"
        self.install(ZSH_CUSTOM=str(elsewhere))
        self.assertTrue((elsewhere / "welcome.zsh").is_symlink())
        self.assertFalse((self.custom / "welcome.zsh").exists())


class RunAgainTest(LinkAssertions):
    def test_running_again_changes_nothing(self):
        self.install()
        before = self.snapshot()
        self.stub_log.unlink()
        self.install("--skip-apt", FAKE_LOGIN_SHELL=str(self.stubs / "zsh"))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.stub_log.exists(), "nothing to download, create or switch")

    def test_existing_ssh_files_are_never_overwritten(self):
        self.put(".ssh/config")
        self.put(".ssh/id_ed25519")
        self.put(".ssh/id_ed25519.pub")
        self.install()
        for name in ("config", "id_ed25519", "id_ed25519.pub"):
            self.assertEqual((self.home / ".ssh" / name).read_text(), "mine\n")

    def test_links_to_removed_commands_are_cleaned_up_but_others_stay(self):
        bin_dir = self.home / ".local/bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "old").symlink_to(self.repo / "bin/old")
        (bin_dir / "other").symlink_to(self.tmp / "missing/other")
        self.install("--cli-only")
        self.assertEqual(sorted(p.name for p in bin_dir.iterdir()), ["other", "pc"])


class BackupTest(LinkAssertions):
    """Nothing of the user's is replaced without keeping a copy."""

    def test_existing_files_are_kept_as_backups(self):
        for dest in LINKS:
            self.put(dest, f"my {dest}\n")
        result = self.install()
        for dest in LINKS:
            with self.subTest(dest):
                self.assert_linked(dest)
                backup = self.home / f"{dest}.pre-pc-config"
                self.assertEqual(backup.read_text(), f"my {dest}\n")
                self.assertIn(str(backup), result.stdout, "say where the copy is")

    def test_an_earlier_backup_is_never_overwritten(self):
        self.put(".config/starship.toml.pre-pc-config", "first\n")
        self.put(".config/starship.toml", "second\n")
        self.install()
        self.assertEqual((self.home / ".config/starship.toml.pre-pc-config").read_text(), "first\n")
        self.assertEqual((self.home / ".config/starship.toml.pre-pc-config.1").read_text(), "second\n")

    def test_a_link_to_the_users_own_file_is_kept(self):
        own = self.tmp / "dotfiles-starship"
        own.write_text("mine\n")
        (self.home / ".config").mkdir()
        (self.home / ".config/starship.toml").symlink_to(own)
        self.install()
        self.assert_linked(".config/starship.toml")
        self.assertEqual(os.readlink(self.home / ".config/starship.toml.pre-pc-config"), str(own))
        self.assertEqual(own.read_text(), "mine\n")

    def test_a_folder_in_the_way_is_kept(self):
        self.put(".config/starship.toml/notes.txt")
        self.install()
        self.assert_linked(".config/starship.toml")
        kept = self.home / ".config/starship.toml.pre-pc-config/notes.txt"
        self.assertEqual(kept.read_text(), "mine\n")

    def test_moving_the_repo_updates_the_links_without_backups(self):
        self.install()
        moved = self.repo.rename(self.tmp / "moved")
        self.install(repo=moved)
        for dest in LINKS:
            with self.subTest(dest):
                self.assert_linked(dest, repo=moved)
        self.assertEqual(self.backups(), [])

    def test_a_folder_that_is_already_the_repos_is_left_alone(self):
        """With ZSH_CUSTOM inside the repo, source and destination are one file."""
        before = (self.repo / "zsh/custom/welcome.zsh").read_text()
        self.install(ZSH_CUSTOM=str(self.repo / "zsh/custom"))
        welcome = self.repo / "zsh/custom/welcome.zsh"
        self.assertFalse(welcome.is_symlink())
        self.assertEqual(welcome.read_text(), before)


class WelcomeNameTest(InstallerTestCase):
    """The name is saved in ~/.zshrc.local, a file every new terminal runs.
    Whatever is typed must come back as plain text and never run as a command."""

    ODD_NAMES = [
        "$(touch pwned)", "`touch pwned`", 'say "hi"', "back\\slash",
        "a&b/c", "it's", "50% $HOME ${USER}",
    ]

    def saved_name(self):
        """What a shell reads back from the file, run in a folder we can inspect."""
        result = subprocess.run(
            ["bash", "-c", 'source "$HOME/.zshrc.local"; printf %s "$PC_WELCOME_NAME"'],
            env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
            cwd=self.tmp, capture_output=True, text=True, check=True)
        return result.stdout

    def test_odd_names_are_saved_as_typed_and_never_run(self):
        for name in self.ODD_NAMES:
            with self.subTest(name):
                (self.home / ".zshrc.local").unlink(missing_ok=True)
                (self.tmp / "pwned").unlink(missing_ok=True)
                self.install("--skip-apt", "--skip-ssh", PC_WELCOME_NAME=name)
                self.assertEqual(self.saved_name(), name)
                self.assertFalse((self.tmp / "pwned").exists())


class SetupEdgeCasesTest(InstallerTestCase):
    def test_a_key_without_its_public_file_does_not_stop_the_install(self):
        ssh = self.home / ".ssh"
        ssh.mkdir()
        (ssh / "id_ed25519").write_text("private\n")
        result = self.install()
        self.assertIn("id_ed25519.pub", result.stdout + result.stderr, "say what is missing")
        self.assertEqual(self.calls("chsh"), [f"chsh -s {self.stubs}/zsh"],
                         "setup went on to the last step")
        self.assertEqual((ssh / "id_ed25519").read_text(), "private\n")
        self.assertFalse((ssh / "id_ed25519.pub").exists(), "never invent a key file")

    def test_install_works_when_user_is_not_set(self):
        self.install(USER=None)
        asked = Path(f"{self.stub_log}.users").read_text().split()
        self.assertEqual(len(asked), 1)
        self.assertTrue(asked[0], "the account lookup needs a real name")


if __name__ == "__main__":
    unittest.main()
