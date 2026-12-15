"""End-to-end tests for the `pc` command: arguments in, text and exit code out."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from gitfixtures import GitRepoTestCase
from pc_cli.main import main


def run(*args) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class MainTest(unittest.TestCase):
    def test_pc_skills_lists_the_catalog(self):
        code, out, _ = run("skills", "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("/office-hours", out)
        self.assertIn("/pstack:unslop", out)

    def test_no_command_prints_help(self):
        code, out, _ = run()
        self.assertEqual(code, 0)
        self.assertIn("skills", out)

    def test_unknown_command_fails(self):
        with self.assertRaises(SystemExit) as ctx:
            run("nope")
        self.assertNotEqual(ctx.exception.code, 0)


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = Path(tempfile.mkdtemp())
        skills = self.claude_dir / "skills"
        for name in ("qa", "retro"):
            (skills / name).mkdir(parents=True)
            (skills / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n")
        self.settings = self.claude_dir / "settings.json"
        self.settings.write_text(json.dumps({"model": "opus"}))

    def test_dry_run_changes_nothing(self):
        code, out, _ = run("skills", "apply", "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 0)
        self.assertIn("retro", out)
        self.assertEqual(json.loads(self.settings.read_text()), {"model": "opus"})

    def test_write_updates_settings_and_keeps_backup(self):
        code, _, _ = run("skills", "apply", "--write",
                         "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 0)
        saved = json.loads(self.settings.read_text())
        self.assertEqual(saved["model"], "opus")
        self.assertEqual(saved["skillOverrides"]["retro"], "off")
        self.assertEqual(saved["skillOverrides"]["qa"], "on")
        backups = list(self.claude_dir.glob("settings.json.bak-*"))
        self.assertEqual(len(backups), 1)

    def test_write_refuses_broken_settings_file(self):
        self.settings.write_text("{broken")
        code, _, err = run("skills", "apply", "--write",
                           "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 1)
        self.assertIn("not valid JSON", err)
        self.assertEqual(self.settings.read_text(), "{broken")


if __name__ == "__main__":
    unittest.main()


class StartTest(GitRepoTestCase):
    """`start` end to end: real repos in a temp ~/dev, output text checked."""

    def test_start_pulls_and_reports(self):
        self.clone("api")
        web = self.clone("web")
        (web / "draft.txt").write_text("wip")
        self.push_new_commit()
        code, out, _ = run("start", "--root", str(self.dev), "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("pulled 1 new commit", out)
        self.assertIn("uncommitted: 1 untracked", out)
        self.assertIn("Needs you: web", out)

    def test_no_pull_changes_nothing(self):
        api = self.clone("api")
        self.push_new_commit()
        code, out, _ = run("start", "--root", str(self.dev), "--no-pull", "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("not pulled: --no-pull", out)
        self.assertFalse((api / "new.txt").exists())

    def test_missing_root_is_an_error(self):
        code, _, err = run("start", "--root", str(self.dev / "nope"))
        self.assertEqual(code, 1)
        self.assertIn("is not a folder", err)

    def test_root_comes_from_env_var(self):
        self.clone("api")
        with mock.patch.dict(os.environ, {"PC_DEV_ROOT": str(self.dev)}):
            code, out, _ = run("start", "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("api", out)
