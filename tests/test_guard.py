"""Tests for the public-repo guard (pc_cli/guard.py).

Test strings that *should* be flagged are built by joining pieces, so this
file itself never contains a real-looking email, path or key. Otherwise the
guard, which scans every tracked file, would flag its own tests.
"""
import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pc_cli.guard import (
    ALLOW_MARKER, GENERIC_RULES, load_personal_words, main, scan_commits, scan_message,
    scan_path, scan_repo, scan_text)

AT = "@"


def rules_hit(text, words=()):
    return [f.rule for f in scan_text("f.txt", text, words)]


class GenericRulesTest(unittest.TestCase):
    def test_flags_a_real_email(self):
        self.assertEqual(rules_hit("contact: jane.doe" + AT + "mailbox.io"), ["email"])

    def test_allows_placeholder_and_noreply_emails(self):
        for ok in ("you" + AT + "example.com",
                   "1234+someone" + AT + "users.noreply.github.com",
                   "noreply" + AT + "anthropic.com",
                   "git" + AT + "github.com:owner/repo.git",
                   # Published addresses of bots that sign commit messages.
                   "Signed-off-by: dependabot[bot] <support" + AT + "github.com>",
                   "Co-authored-by: Cursor <cursoragent" + AT + "cursor.com>"):
            with self.subTest(ok):
                self.assertEqual(rules_hit(ok), [])

    def test_flags_home_folders_with_a_real_name(self):
        self.assertEqual(rules_hit("cd /" + "home/janedoe/dev"), ["home-path"])
        self.assertEqual(rules_hit("C:\\" + "Users\\janedoe\\Documents"), ["windows-user-path"])
        self.assertEqual(rules_hit("/mnt/c/" + "Users/janedoe/.claude"), ["windows-user-path"])

    def test_flags_home_folders_without_a_trailing_slash(self):
        home = "/" + "home/janedoe"
        for text in (home, f"HOME={home}", f'"{home}"', f"in {home}.", f"({home})",
                     f"PATH={home}:/usr/bin", f"cd {home} && ls"):
            with self.subTest(text):
                self.assertEqual(rules_hit(text), ["home-path"])

    def test_flags_mac_home_folders(self):
        home = "/" + "Users/janedoe"
        for text in (home, f"cd {home}/dev", f"in {home}.", f"file://{home}/x",
                     f"PATH=/bin:{home}/bin"):
            with self.subTest(text):
                self.assertEqual(rules_hit(text), ["mac-home-path"])

    def test_flags_windows_user_folders_in_every_spelling_once(self):
        # JSON doubles the backslashes; many tools print forward slashes.
        for text in ("C:\\\\" + "Users\\\\janedoe", "C:/" + "Users/janedoe/x"):
            with self.subTest(text):
                self.assertEqual(rules_hit(text), ["windows-user-path"])

    def test_allows_home_like_paths_that_name_nobody(self):
        for ok in ("/home/username", "/home/username.", "(/home/me)", "/home/me:/bin",
                   "/home/$USER", "/home/...", "ls /home/", "/Users/<you>/dev",
                   "/Users/username", "/Users/Shared/x", "/Users/runner/work",
                   "https://example.com/home/news", "https://example.com/Users/list"):
            with self.subTest(ok):
                self.assertEqual(rules_hit(ok), [])

    def test_a_placeholder_prefix_does_not_hide_a_real_name(self):
        for name in ("userjane", "me.jane", "me-jane"):
            with self.subTest(name):
                self.assertEqual(rules_hit("/" + "home/" + name), ["home-path"])

    def test_allows_placeholder_home_folders(self):
        for ok in ("/home/username/file", "/home/<you>/x", "/mnt/c/Users/<you>/.claude",
                   "C:\\Users\\<you>", "/home/runner/work", "$HOME/dev",
                   "set by /some/not/home/directory/file"):
            with self.subTest(ok):
                self.assertEqual(rules_hit(ok), [])

    def test_flags_tokens_and_private_keys(self):
        cases = {
            "private-key": "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
            "github-token": "ghp_" + "a" * 36,
            "aws-key": "AKIA" + "ABCDEFGHIJKLMNOP",
            "anthropic-key": "sk-ant-" + "api03-" + "x" * 30,
            "google-oauth-secret": "GOCSPX-" + "y" * 28,
        }
        for rule, text in cases.items():
            with self.subTest(rule):
                self.assertEqual(rules_hit(text), [rule])

    def test_allow_marker_silences_a_line(self):
        line = "jane" + AT + "mailbox.io  # " + ALLOW_MARKER
        self.assertEqual(rules_hit(line), [])

    def test_every_rule_has_a_message(self):
        for rule in GENERIC_RULES:
            self.assertTrue(rule.message, rule.name)


class PersonalWordsTest(unittest.TestCase):
    def test_flags_personal_words_as_whole_words_ignoring_case(self):
        self.assertEqual(rules_hit("Welcome back, ZORBLAX!", ["zorblax"]), ["personal-word"])
        self.assertEqual(rules_hit("zorblaxian", ["zorblax"]), [])

    def test_never_prints_the_personal_word(self):
        # CI logs of a public repo are public too: the report must not leak it.
        finding = scan_text("f.txt", "hello zorblax", ["zorblax"])[0]
        self.assertNotIn("zorblax", str(finding).lower())

    def test_loads_words_from_file_and_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "words"
            path.write_text("# comment\nalpha\n\n  beta  \n", encoding="utf-8")
            words = load_personal_words(path, env={"PUBLIC_GUARD_WORDS": "gamma, delta\nepsilon"})
        self.assertEqual(words, ["alpha", "beta", "gamma", "delta", "epsilon"])

    def test_missing_file_and_env_mean_no_words(self):
        self.assertEqual(load_personal_words(Path("/does/not/exist"), env={}), [])


class ScanRepoTest(unittest.TestCase):
    def _repo(self, tmp):
        def git(*args):
            subprocess.run(["git", *args], cwd=tmp, check=True, capture_output=True)
        git("init", "-q")
        return git

    def test_scans_tracked_files_and_skips_binary_and_untracked(self):
        with tempfile.TemporaryDirectory() as tmp:
            git = self._repo(tmp)
            Path(tmp, "clean.md").write_text("all good\n", encoding="utf-8")
            Path(tmp, "leak.md").write_text("x\nmail jane" + AT + "mailbox.io\n", encoding="utf-8")
            Path(tmp, "blob.bin").write_bytes(b"\x00\x01jane" + AT.encode() + b"mailbox.io")
            Path(tmp, "untracked.md").write_text("jane" + AT + "mailbox.io\n", encoding="utf-8")
            git("add", "clean.md", "leak.md", "blob.bin")
            findings = scan_repo(Path(tmp), staged=False, words=[])
        self.assertEqual([(f.path, f.line, f.rule) for f in findings],
                         [("leak.md", 2, "email")])

    def test_staged_mode_reads_the_staged_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            git = self._repo(tmp)
            Path(tmp, "a.md").write_text("jane" + AT + "mailbox.io\n", encoding="utf-8")
            git("add", "a.md")
            # The working copy is fixed but not staged: the commit would still leak.
            Path(tmp, "a.md").write_text("fixed\n", encoding="utf-8")
            findings = scan_repo(Path(tmp), staged=True, words=[])
        self.assertEqual([f.rule for f in findings], ["email"])


    def test_scans_names_of_binary_files_and_targets_of_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            git = self._repo(tmp)
            Path(tmp, "zorblax.bin").write_bytes(b"\x00\x01")
            Path(tmp, "link").symlink_to("/" + "home/janedoe")
            git("add", "-A")
            for staged in (False, True):
                with self.subTest(staged=staged):
                    findings = scan_repo(Path(tmp), staged=staged, words=["zorblax"])
                    self.assertEqual(sorted(f.rule for f in findings),
                                     ["home-path", "personal-word"])

    def test_a_personal_file_name_is_hidden_in_every_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            git = self._repo(tmp)
            Path(tmp, "zorblax.md").write_text("jane" + AT + "mailbox.io\n", encoding="utf-8")
            git("add", "-A")
            findings = scan_repo(Path(tmp), staged=False, words=["zorblax"])
        self.assertEqual([f.rule for f in findings], ["personal-word", "email"])
        self.assertNotIn("zorblax", " ".join(map(str, findings)))


class ScanPathTest(unittest.TestCase):
    def test_finds_personal_words_between_file_name_separators(self):
        for name in ("zorblax.md", "docs/zorblax-notes.md", "my_Zorblax_notes.md", "zorblax/a"):
            with self.subTest(name):
                self.assertEqual([f.rule for f in scan_path(name, ["zorblax"])],
                                 ["personal-word"])

    def test_ignores_longer_words_and_clean_names(self):
        for name in ("zorblaxian.md", "docs/guide.md", "zsh/.zshrc"):
            with self.subTest(name):
                self.assertEqual(scan_path(name, ["zorblax"]), [])

    def test_applies_the_generic_rules_and_hides_the_match(self):
        findings = scan_path("mail/jane" + AT + "mailbox.io.txt")
        self.assertEqual([f.rule for f in findings], ["email"])
        self.assertNotIn("jane", str(findings[0]))
        self.assertTrue(str(findings[0]).startswith("mail/***"), str(findings[0]))


class ScanMessageTest(unittest.TestCase):
    def test_flags_subject_and_body(self):
        text = "Fix zorblax\n\nSeen in /" + "home/janedoe\n"
        self.assertEqual([(f.line, f.rule) for f in scan_message(text, ["zorblax"])],
                         [(1, "personal-word"), (3, "home-path")])

    def test_ignores_what_git_removes_from_the_message(self):
        # Git's own help lines, and the diff `git commit --verbose` shows below the
        # scissors line, never reach the commit.
        text = ("Fix it\n# Author: Jane <jane" + AT + "mailbox.io>\n"
                "# ------------------------ >8 ------------------------\n"
                "-old zorblax line\n")
        self.assertEqual(scan_message(text, ["zorblax"]), [])


class CommitHistoryTest(unittest.TestCase):
    """Commit messages in a real repo, through the same entry point CI and the hook use."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        self.commit("old mention of zorblax")
        self.git("tag", "base")

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=you" + AT + "example.com", *args],
            cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def run_main(self, *args):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"PUBLIC_GUARD_WORDS": "zorblax"}), \
                contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            code = main(["--repo", str(self.repo), *args])
        return code, out.getvalue()

    def test_scans_only_the_commits_in_the_range(self):
        self.commit("clean")
        self.assertEqual(scan_commits(self.repo, "base..HEAD", ["zorblax"]), [])
        self.commit("subject\n\nabout zorblax")
        self.commit("clean again")
        findings = scan_commits(self.repo, "base..HEAD", ["zorblax"])
        self.assertEqual([(f.path, f.line, f.rule) for f in findings],
                         [("commit " + self.git("rev-parse", "HEAD~1")[:12], 3, "personal-word")])

    def test_command_fails_on_a_leak_in_the_range_without_printing_it(self):
        self.commit("about zorblax")
        self.assertEqual(self.run_main()[0], 0)
        code, output = self.run_main("--commits", "base..HEAD")
        self.assertEqual(code, 1)
        self.assertNotIn("zorblax", output)

    def test_an_unreadable_range_is_an_error_not_a_pass(self):
        with self.assertRaises(SystemExit) as caught:
            self.run_main("--commits", "missing..HEAD")
        self.assertNotEqual(caught.exception.code, 0)

    def test_commit_msg_hook_blocks_a_leaking_message(self):
        source = Path(__file__).resolve().parents[1]
        shutil.copytree(source / ".githooks", self.repo / ".githooks")
        shutil.copytree(source / "cli", self.repo / "cli")
        (self.repo / ".public-guard.local").write_text("zorblax\n", encoding="utf-8")
        self.git("config", "core.hooksPath", ".githooks")
        self.commit("clean message")
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            self.commit("about zorblax")
        self.assertIn("personal-word", caught.exception.stderr)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "clean message")


class RealRepoTest(unittest.TestCase):
    def test_this_repo_is_clean(self):
        repo = Path(__file__).resolve().parents[1]
        if not (repo / ".git").exists():
            self.skipTest("not a git checkout")
        words = load_personal_words(repo / ".public-guard.local", env=os.environ)
        findings = scan_repo(repo, staged=False, words=words)
        self.assertEqual([str(f) for f in findings], [])


if __name__ == "__main__":
    unittest.main()
