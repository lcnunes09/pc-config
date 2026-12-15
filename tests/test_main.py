"""End-to-end tests for the `pc` command: arguments in, text and exit code out."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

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
