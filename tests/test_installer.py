"""install.sh, run from start to end in a throwaway home folder.

~/.zshrc has its own rules and its own tests, in test_zshrc_loader.py.
"""
import os
import unittest

from installerfixtures import InstallerTestCase

# Every link the installer makes: path in home -> file in the repo.
LINKS = {
    ".p10k.zsh": "zsh/.p10k.zsh",
    ".config/starship.toml": "config/starship.toml",
    ".oh-my-zsh/custom/welcome.zsh": "zsh/custom/welcome.zsh",
    ".oh-my-zsh/custom/welcome-messages.zsh": "zsh/custom/welcome-messages.zsh",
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
        self.put(".p10k.zsh.pre-pc-config", "first\n")
        self.put(".p10k.zsh", "second\n")
        self.install()
        self.assertEqual((self.home / ".p10k.zsh.pre-pc-config").read_text(), "first\n")
        self.assertEqual((self.home / ".p10k.zsh.pre-pc-config.1").read_text(), "second\n")

    def test_a_link_to_the_users_own_file_is_kept(self):
        own = self.tmp / "dotfiles-p10k"
        own.write_text("mine\n")
        (self.home / ".p10k.zsh").symlink_to(own)
        self.install()
        self.assert_linked(".p10k.zsh")
        self.assertEqual(os.readlink(self.home / ".p10k.zsh.pre-pc-config"), str(own))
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


if __name__ == "__main__":
    unittest.main()
