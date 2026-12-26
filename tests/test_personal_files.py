"""The prompt settings and the welcome messages are personal.

The repo only ships generic defaults (zsh/defaults/). The installer copies each
one once into a file of the user's own, outside git, and never touches it again.
So editing your prompt or your welcome messages can't conflict with `git pull`,
and a fork has nothing of its owner's to inherit.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from installerfixtures import InstallerTestCase

REPO = Path(__file__).resolve().parents[1]
P10K = "zsh/defaults/p10k.zsh"
MESSAGES = "zsh/defaults/welcome-messages.zsh"
MY_P10K = ".p10k.zsh"
MY_MESSAGES = ".config/pc-config/welcome-messages.zsh"
OLD_MESSAGES_LINK = ".oh-my-zsh/custom/welcome-messages.zsh"


class PersonalFilesTestCase(InstallerTestCase):
    def default(self, rel):
        return (self.repo / rel).read_text()

    def put(self, dest, text="mine\n"):
        path = self.home / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def read(self, dest):
        return (self.home / dest).read_text()


class FreshInstallTest(PersonalFilesTestCase):
    def test_the_repo_ships_defaults_and_no_personal_copies(self):
        self.assertTrue((self.repo / P10K).is_file())
        self.assertTrue((self.repo / MESSAGES).is_file())
        self.assertFalse((self.repo / "zsh/.p10k.zsh").exists())
        self.assertFalse((self.repo / "zsh/custom/welcome-messages.zsh").exists())

    def test_copies_each_default_as_a_real_file(self):
        self.install()
        for dest, default in ((MY_P10K, P10K), (MY_MESSAGES, MESSAGES)):
            with self.subTest(dest):
                self.assertFalse((self.home / dest).is_symlink(), "a copy, not a link")
                self.assertEqual(self.read(dest), self.default(default))
        self.assertEqual(self.backups(), [])

    def test_does_not_link_the_messages_into_oh_my_zsh(self):
        """Oh My Zsh loads every *.zsh there, which would run the file twice."""
        self.install()
        self.assertFalse((self.custom / "welcome-messages.zsh").exists())

    def test_the_messages_follow_xdg_config_home(self):
        xdg = self.tmp / "xdg"
        self.install(XDG_CONFIG_HOME=str(xdg))
        self.assertEqual((xdg / "pc-config/welcome-messages.zsh").read_text(),
                         self.default(MESSAGES))
        self.assertFalse((self.home / MY_MESSAGES).exists())


class RerunTest(PersonalFilesTestCase):
    def test_your_edits_survive_a_second_install(self):
        self.install()
        self.put(MY_P10K, "my prompt\n")
        self.put(MY_MESSAGES, "my messages\n")
        self.install()
        self.assertEqual(self.read(MY_P10K), "my prompt\n")
        self.assertEqual(self.read(MY_MESSAGES), "my messages\n")
        self.assertEqual(self.backups(), [])

    def test_a_file_you_already_had_is_kept_untouched(self):
        """Made by `p10k configure`, for example: no backup is needed, as
        nothing is replaced."""
        self.put(MY_P10K, "from the wizard\n")
        self.install()
        self.assertEqual(self.read(MY_P10K), "from the wizard\n")
        self.assertEqual(self.backups(), [])

    def test_a_link_to_your_own_file_is_kept(self):
        own = self.tmp / "dotfiles-p10k"
        own.write_text("mine\n")
        (self.home / MY_P10K).symlink_to(own)
        self.install()
        self.assertEqual(os.readlink(self.home / MY_P10K), str(own))
        self.assertEqual(own.read_text(), "mine\n")
        self.assertEqual(self.backups(), [])


class UpgradeTest(PersonalFilesTestCase):
    """Machines set up before this change have links into the repo."""

    def link_to_repo(self, dest, old_path, text=None):
        target = self.repo / old_path
        if text is not None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        (self.home / dest).parent.mkdir(parents=True, exist_ok=True)
        (self.home / dest).symlink_to(target)

    def test_a_linked_prompt_becomes_a_copy_with_your_edits(self):
        self.link_to_repo(MY_P10K, "zsh/.p10k.zsh", "my tuned prompt\n")
        self.install()
        self.assertFalse((self.home / MY_P10K).is_symlink())
        self.assertEqual(self.read(MY_P10K), "my tuned prompt\n")
        self.assertEqual(self.backups(), [])

    def test_a_linked_prompt_whose_file_is_gone_gets_the_default(self):
        self.link_to_repo(MY_P10K, "zsh/.p10k.zsh")
        self.install()
        self.assertFalse((self.home / MY_P10K).is_symlink())
        self.assertEqual(self.read(MY_P10K), self.default(P10K))

    def test_linked_messages_move_to_your_config_folder(self):
        self.link_to_repo(OLD_MESSAGES_LINK, "zsh/custom/welcome-messages.zsh",
                          "my own messages\n")
        self.install()
        self.assertEqual(self.read(MY_MESSAGES), "my own messages\n")
        self.assertFalse((self.home / OLD_MESSAGES_LINK).exists())
        self.assertFalse((self.home / OLD_MESSAGES_LINK).is_symlink())
        self.assertEqual(self.backups(), [])

    def test_a_broken_link_to_the_messages_is_removed(self):
        self.link_to_repo(OLD_MESSAGES_LINK, "zsh/custom/welcome-messages.zsh")
        self.install()
        self.assertFalse((self.home / OLD_MESSAGES_LINK).is_symlink())
        self.assertEqual(self.read(MY_MESSAGES), self.default(MESSAGES))

    def test_a_messages_file_of_your_own_in_oh_my_zsh_is_left_alone(self):
        self.put(OLD_MESSAGES_LINK, "not from this repo\n")
        self.install()
        self.assertEqual(self.read(OLD_MESSAGES_LINK), "not from this repo\n")
        self.assertEqual(self.read(MY_MESSAGES), self.default(MESSAGES))


@unittest.skipUnless(shutil.which("zsh"), "zsh is not installed")
class WelcomeLookupTest(PersonalFilesTestCase):
    """welcome.zsh reads your messages first, and the repo's defaults otherwise."""

    def banner(self, **env):
        script = ('autoload -Uz add-zsh-hook; source "$PC_REPO/zsh/custom/welcome.zsh"; '
                  "_pc_welcome_show")
        base = {"HOME": str(self.home), "PATH": os.environ["PATH"],
                "PC_REPO": str(self.repo), "PC_CONFIG_REPO": str(self.repo)}
        return subprocess.run(["zsh", "-f", "-c", script], env={**base, **env},
                              capture_output=True, text=True, timeout=30).stdout

    def messages_saying(self, text):
        return f'_pc_welcome_message_for_hour() {{ print -r -- "{text}"; }}\n'

    def test_your_messages_win(self):
        self.put(MY_MESSAGES, self.messages_saying("FROM-MY-FILE"))
        self.assertIn("FROM-MY-FILE", self.banner())

    def test_xdg_config_home_is_respected(self):
        xdg = self.tmp / "xdg"
        (xdg / "pc-config").mkdir(parents=True)
        (xdg / "pc-config/welcome-messages.zsh").write_text(self.messages_saying("FROM-XDG"))
        self.assertIn("FROM-XDG", self.banner(XDG_CONFIG_HOME=str(xdg)))

    def test_without_your_file_the_repo_defaults_are_used(self):
        (self.repo / MESSAGES).write_text(self.messages_saying("FROM-DEFAULTS"))
        self.assertIn("FROM-DEFAULTS", self.banner())


@unittest.skipUnless(shutil.which("zsh"), "zsh is not installed")
class PromptLookupTest(unittest.TestCase):
    """A new terminal reads your ~/.p10k.zsh, and the repo's default when you
    have none yet (the installer has not been re-run after an upgrade)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "home"
        self.fake_repo = Path(tmp.name).resolve() / "repo"
        (self.home / ".oh-my-zsh").mkdir(parents=True)
        (self.home / ".oh-my-zsh/oh-my-zsh.sh").write_text("")
        (self.fake_repo / "zsh/defaults").mkdir(parents=True)
        (self.fake_repo / P10K).write_text("PROMPT_FROM=repo-default\n")
        self.env = {"HOME": str(self.home), "PATH": os.environ["PATH"],
                    "PC_CONFIG_REPO": str(self.fake_repo)}

    def prompt_source(self):
        result = subprocess.run(
            ["zsh", "-f", "-c", f'source "{REPO}/zsh/.zshrc"; print -r -- "$PROMPT_FROM"'],
            env=self.env, cwd=self.home, capture_output=True, text=True, timeout=30)
        return result.stdout.strip()

    def test_your_own_file_wins(self):
        (self.home / MY_P10K).write_text("PROMPT_FROM=mine\n")
        self.assertEqual(self.prompt_source(), "mine")

    def test_without_your_file_the_repo_default_is_used(self):
        self.assertEqual(self.prompt_source(), "repo-default")


if __name__ == "__main__":
    unittest.main()
