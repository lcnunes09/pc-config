"""install.sh sets up ~/.zshrc as a small file of the user's own that loads
the repo's zsh config, instead of a link into the repo.

Why: many installers (nvm, bun, other projects' setup scripts) append lines to
~/.zshrc. When ~/.zshrc was a link to zsh/.zshrc, those lines landed in the
tracked repo file, kept showing up in `git status`, and could carry personal
paths into a public repo. A loader file keeps them on the machine.

These tests run the real script against a throwaway $HOME and a throwaway
repo, so they check what actually happens on disk.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from gitfixtures import GIT_TEST_ENV, git

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "setup-zshrc.sh"
BEGIN = "# >>> pc-config >>>"
END = "# <<< pc-config <<<"


class ZshrcLoaderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.repo = self.tmp / "pc-config"
        (self.repo / "zsh").mkdir(parents=True)
        self.repo_zshrc = self.repo / "zsh" / ".zshrc"
        self.repo_zshrc.write_text("# shared config\n")
        self.zshrc = self.home / ".zshrc"

    def run_setup(self, repo=None):
        env = {**os.environ, **GIT_TEST_ENV, "HOME": str(self.home)}
        return subprocess.run(["bash", str(SCRIPT), str(repo or self.repo)],
                              env=env, check=True, capture_output=True, text=True)

    def backups(self):
        return sorted(p.name for p in self.home.iterdir() if p.name.startswith(".zshrc.pre-pc-config"))

    def loader_block(self):
        text = self.zshrc.read_text()
        return text[text.index(BEGIN):text.index(END) + len(END)]

    def test_fresh_home_gets_a_loader_file_not_a_link(self):
        self.run_setup()
        self.assertFalse(self.zshrc.is_symlink())
        text = self.zshrc.read_text()
        self.assertIn(BEGIN, text)
        self.assertIn(f"source {self.repo_zshrc}", text)
        self.assertEqual(self.backups(), [])

    def test_loader_tells_the_repo_config_where_the_repo_is(self):
        self.run_setup()
        self.assertIn(f"export PC_CONFIG_REPO={self.repo}", self.loader_block())

    def test_lines_a_tool_appends_stay_out_of_the_repo(self):
        self.run_setup()
        with self.zshrc.open("a") as f:
            f.write("export SOME_TOOL=1\n")
        self.assertEqual(self.repo_zshrc.read_text(), "# shared config\n")

    def test_old_link_into_the_repo_is_replaced(self):
        self.zshrc.symlink_to(self.repo_zshrc)
        self.run_setup()
        self.assertFalse(self.zshrc.is_symlink())
        self.assertIn(BEGIN, self.zshrc.read_text())
        self.assertEqual(self.repo_zshrc.read_text(), "# shared config\n")
        self.assertEqual(self.backups(), [], "a clean link holds nothing to back up")

    def test_old_link_with_lines_tools_added_saves_a_copy_first(self):
        git(self.repo, "init", "-q")
        git(self.repo, "add", ".")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com",
            "commit", "-q", "-m", "seed")
        self.zshrc.symlink_to(self.repo_zshrc)
        with self.repo_zshrc.open("a") as f:
            f.write("export ADDED_BY_A_TOOL=1\n")
        result = self.run_setup()
        self.assertFalse(self.zshrc.is_symlink())
        [backup] = self.backups()
        self.assertIn("ADDED_BY_A_TOOL", (self.home / backup).read_text())
        self.assertIn("git restore zsh/.zshrc", result.stdout + result.stderr)

    def test_own_zshrc_is_backed_up_not_lost(self):
        self.zshrc.write_text("alias mine=true\n")
        self.run_setup()
        [backup] = self.backups()
        self.assertEqual((self.home / backup).read_text(), "alias mine=true\n")
        self.assertIn(BEGIN, self.zshrc.read_text())

    def test_a_broken_link_is_not_an_earlier_zshrc(self):
        """A link to a file that is gone holds nothing to keep, so nothing is saved."""
        self.zshrc.symlink_to(self.tmp / "gone" / ".zshrc")
        result = self.run_setup()
        self.assertEqual(self.backups(), [])
        self.assertNotIn("previous", result.stdout + result.stderr)
        self.assertFalse(self.zshrc.is_symlink())
        self.assertIn(BEGIN, self.zshrc.read_text())

    def test_an_empty_zshrc_is_not_saved_either(self):
        self.zshrc.write_text("")
        result = self.run_setup()
        self.assertEqual(self.backups(), [])
        self.assertNotIn("previous", result.stdout + result.stderr)
        self.assertIn(BEGIN, self.zshrc.read_text())

    def test_second_backup_never_overwrites_the_first(self):
        (self.home / ".zshrc.pre-pc-config").write_text("first\n")
        self.zshrc.write_text("second\n")
        self.run_setup()
        contents = sorted((self.home / b).read_text() for b in self.backups())
        self.assertEqual(contents, ["first\n", "second\n"])

    def test_link_to_somewhere_else_is_kept_as_a_backup(self):
        elsewhere = self.tmp / "other-dotfiles-zshrc"
        elsewhere.write_text("other\n")
        self.zshrc.symlink_to(elsewhere)
        self.run_setup()
        [backup] = self.backups()
        self.assertTrue((self.home / backup).is_symlink())
        self.assertEqual(elsewhere.read_text(), "other\n")

    def test_running_again_changes_nothing(self):
        self.run_setup()
        with self.zshrc.open("a") as f:
            f.write("export SOME_TOOL=1\n")
        before = self.zshrc.read_text()
        self.run_setup()
        self.assertEqual(self.zshrc.read_text(), before)
        self.assertEqual(before.count(BEGIN), 1)
        self.assertEqual(self.backups(), [])

    def test_moved_repo_updates_the_block_and_keeps_the_rest(self):
        self.run_setup()
        with self.zshrc.open("a") as f:
            f.write("export SOME_TOOL=1\n")
        moved = self.tmp / "moved" / "pc-config"
        shutil.copytree(self.repo, moved)
        self.run_setup(repo=moved)
        text = self.zshrc.read_text()
        self.assertIn(f"source {moved}/zsh/.zshrc", text)
        self.assertNotIn(f"source {self.repo_zshrc}", text)
        self.assertIn("export SOME_TOOL=1", text)
        self.assertEqual(text.count(BEGIN), 1)

    def test_odd_characters_in_the_repo_path_are_quoted(self):
        odd = self.tmp / "my $repo; touch pwned"
        shutil.copytree(self.repo, odd)
        self.run_setup(repo=odd)
        self.assert_loader_points_at(odd)

    def test_moving_to_an_odd_path_keeps_the_quoting(self):
        self.run_setup()
        odd = self.tmp / "my \\ $repo; touch pwned"
        shutil.copytree(self.repo, odd)
        self.run_setup(repo=odd)
        self.assert_loader_points_at(odd)

    def assert_loader_points_at(self, odd):
        result = subprocess.run(
            ["bash", "-c", f"source {self.zshrc}; echo \"$PC_CONFIG_REPO\""],
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True, text=True, check=True, cwd=self.tmp)
        self.assertEqual(result.stdout.strip(), str(odd))
        self.assertFalse((self.tmp / "pwned").exists())


if __name__ == "__main__":
    unittest.main()
