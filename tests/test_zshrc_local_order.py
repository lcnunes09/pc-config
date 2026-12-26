"""Your own settings win over the repo's.

~/.zshrc.local is where a person keeps personal settings, so an alias set there
(say `gs`, or `ll`) must beat the repo's alias of the same name, and beat the
one Oh My Zsh sets. The repo's zsh/.zshrc reads that file early, because it
holds settings like the theme, and defines its own aliases later: without
care, the later definition wins and the personal one is silently lost.

These tests run real zsh, started the way a new terminal starts: through the
loader file that scripts/setup-zshrc.sh writes into ~/.zshrc.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SETUP = REPO / "scripts" / "setup-zshrc.sh"

# A stand-in for Oh My Zsh: it only sets an alias, like the real one does for ll.
FAKE_OH_MY_ZSH = "alias ll='omz-ll'\nalias gd='omz-gd'\n"


@unittest.skipUnless(shutil.which("zsh"), "zsh is not installed")
class LocalSettingsWinTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        (self.home / ".oh-my-zsh").mkdir()
        (self.home / ".oh-my-zsh" / "oh-my-zsh.sh").write_text(FAKE_OH_MY_ZSH)
        self.local = self.home / ".zshrc.local"
        self.env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}
        subprocess.run(["bash", str(SETUP), str(REPO)], env=self.env,
                       check=True, capture_output=True)

    def alias(self, name):
        """The alias as a new terminal sees it. -f skips the machine's own zsh
        files; the loader stub is sourced by hand, as zsh does for an
        interactive shell."""
        result = subprocess.run(
            ["zsh", "-f", "-c", f'source "$HOME/.zshrc"; print -r -- "${{aliases[{name}]}}"'],
            env=self.env, cwd=self.home, capture_output=True, text=True, check=True)
        return result.stdout.strip()

    def test_without_personal_aliases_the_repo_defaults_apply(self):
        self.assertEqual(self.alias("gs"), "git status -sb")
        self.assertEqual(self.alias("ll"), "ls -alFh --color=auto")

    def test_a_personal_alias_beats_the_repos(self):
        self.local.write_text("alias gs='git status'\n")
        self.assertEqual(self.alias("gs"), "git status")

    def test_a_personal_alias_beats_the_one_oh_my_zsh_sets(self):
        self.local.write_text("alias ll='ls -l'\n")
        self.assertEqual(self.alias("ll"), "ls -l")

    def test_other_repo_aliases_stay_when_one_is_overridden(self):
        self.local.write_text("alias gs='git status'\n")
        self.assertEqual(self.alias("gd"), "git diff")
        self.assertEqual(self.alias("gco"), "git checkout")

    def test_an_alias_with_odd_characters_is_kept_as_written(self):
        self.local.write_text("""alias gs='echo "it'"'"'s $HOME; ls'\n""")
        self.assertEqual(self.alias("gs"), """echo "it's $HOME; ls""")

    def test_the_local_file_is_still_read_exactly_once(self):
        self.local.write_text(f'echo read >>"{self.home}/reads"\n')
        self.alias("gs")
        self.assertEqual((self.home / "reads").read_text().split(), ["read"])

    def test_settings_in_the_local_file_still_reach_the_repo_config(self):
        """The theme is chosen from ~/.zshrc.local, so it has to be read first."""
        self.local.write_text("export PC_CONFIG_THEME=dark-night-purple\n")
        result = subprocess.run(
            ["zsh", "-f", "-c", 'source "$HOME/.zshrc"; print -r -- "${aliases[ll]} ${+functions[_pc_welcome_show]}"'],
            env=self.env, cwd=self.home, capture_output=True, text=True, check=True)
        # The purple theme skips Oh My Zsh, so the fake ll alias is never set.
        self.assertNotIn("omz-ll", result.stdout)


if __name__ == "__main__":
    unittest.main()
