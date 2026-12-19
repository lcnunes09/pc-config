"""Tests for the public-repo guard (pc_cli/guard.py).

Test strings that *should* be flagged are built by joining pieces, so this
file itself never contains a real-looking email, path or key. Otherwise the
guard, which scans every tracked file, would flag its own tests.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from pc_cli.guard import (
    ALLOW_MARKER, GENERIC_RULES, load_personal_words, scan_text, scan_repo)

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
                   "git" + AT + "github.com:owner/repo.git"):
            with self.subTest(ok):
                self.assertEqual(rules_hit(ok), [])

    def test_flags_home_folders_with_a_real_name(self):
        self.assertEqual(rules_hit("cd /" + "home/janedoe/dev"), ["home-path"])
        self.assertEqual(rules_hit("C:\\" + "Users\\janedoe\\Documents"), ["windows-user-path"])
        self.assertEqual(rules_hit("/mnt/c/" + "Users/janedoe/.claude"), ["windows-user-path"])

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
