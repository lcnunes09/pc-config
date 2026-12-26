"""What the installer scripts print and download, pinned down so that moving the
shared code into scripts/lib/ cannot change it.

Messages: every script prints progress as a cyan `==>` line and problems as a
yellow `!!>` line. Downloads: each extra Oh My Zsh piece is cloned once, shallow,
into the custom folder, and is skipped when it is already there.
"""
import os
import subprocess

from installerfixtures import InstallerTestCase

LOG = "\033[1;36m==>\033[0m "
WARN = "\033[1;33m!!>\033[0m "

# What install.sh clones: progress line, address, folder inside the custom folder.
CLONES = [
    ("Installing Powerlevel10k theme...",
     "https://github.com/romkatv/powerlevel10k.git", "themes/powerlevel10k"),
    ("Installing zsh-autosuggestions...",
     "https://github.com/zsh-users/zsh-autosuggestions", "plugins/zsh-autosuggestions"),
    ("Installing zsh-syntax-highlighting...",
     "https://github.com/zsh-users/zsh-syntax-highlighting", "plugins/zsh-syntax-highlighting"),
]


class MessageTest(InstallerTestCase):
    def test_every_script_prints_progress_with_the_same_prefix(self):
        out = self.install().stdout
        for line in ("pc-config installer (repo: ", "Installing apt packages...",
                     "Setting up ~/.zshrc to load the repo's zsh config...",  # install.sh
                     "Creating ~/.zshrc.local...",                            # setup-welcome.sh
                     "Running SSH setup...", "Installing SSH config...",      # setup-ssh.sh
                     "Creating ~/.zshrc"):                                    # setup-zshrc.sh
            with self.subTest(line):
                self.assertIn(LOG + line, out)

    def test_install_warnings_use_the_warning_prefix(self):
        result = self.install("--skip-apt")
        self.assertIn(WARN + "Skipping apt package install (--skip-apt)", result.stdout)

    def test_backup_warnings_use_the_warning_prefix(self):
        (self.home / ".config").mkdir()
        (self.home / ".config" / "starship.toml").write_text("mine\n")
        (self.home / ".zshrc").write_text("mine\n")
        out = self.install().stdout
        self.assertIn(WARN + f"Your previous {self.home}/.config/starship.toml was moved to", out)
        self.assertIn(WARN + "Your previous ~/.zshrc was moved to", out)

    def test_ssh_warnings_use_the_warning_prefix(self):
        ssh = self.home / ".ssh"
        ssh.mkdir()
        (ssh / "id_ed25519").write_text("private\n")
        out = self.install().stdout
        self.assertIn(WARN + "Missing " + str(ssh / "id_ed25519.pub"), out)


class DownloadTest(InstallerTestCase):
    def test_each_piece_is_cloned_once_shallow_into_the_custom_folder(self):
        out = self.install().stdout
        self.assertEqual(self.calls("git"), [
            f"git clone --depth=1 {url} {self.custom / folder}" for _, url, folder in CLONES])
        for message, _, _ in CLONES:
            with self.subTest(message):
                self.assertIn(LOG + message, out)

    def test_a_piece_that_is_already_there_is_not_downloaded_again(self):
        (self.custom / "plugins" / "zsh-autosuggestions").mkdir(parents=True)
        out = self.install().stdout
        self.assertEqual(len(self.calls("git")), 2)
        self.assertNotIn("Installing zsh-autosuggestions", out)

    def test_the_custom_folder_setting_picks_where_pieces_go(self):
        elsewhere = self.tmp / "elsewhere"
        self.install(ZSH_CUSTOM=str(elsewhere))
        for _, _, folder in CLONES:
            with self.subTest(folder):
                self.assertTrue((elsewhere / folder).is_dir())


class RunFromAnywhereTest(InstallerTestCase):
    """The scripts find the shared files next to themselves, not in the folder
    the user happens to be standing in."""

    def run_script(self, name, *args):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir(exist_ok=True)
        env = {"HOME": str(self.home), "USER": "tester", "PATH": os.environ["PATH"],
               "PC_WELCOME_NAME": "Tester"}
        return subprocess.run(
            ["bash", str(self.repo / "scripts" / name), *args], cwd=elsewhere, env=env,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)

    def test_each_script_prints_its_messages_when_started_from_another_folder(self):
        for script, line in (("setup-welcome.sh", "Creating ~/.zshrc.local..."),
                             ("setup-zshrc.sh", "Created ~/.zshrc that loads pc-config")):
            with self.subTest(script):
                result = self.run_script(script)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(LOG + line, result.stdout)
