"""End-to-end tests for the `pc` command: arguments in, text and exit code out."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from gitfixtures import (GitRepoTestCase, git, make_unreadable, merge_on_remote,
                         start_branch)
from pc_cli.main import main
from pc_cli.paths import home_relative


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
        self.assertIn("pc skills apply", out)

    def test_help_command_lists_every_command_with_examples(self):
        code, out, _ = run("help", "--no-color")
        self.assertEqual(code, 0)
        for command in ("pc skills apply", "pc gstack install", "pc start", "pc help"):
            self.assertIn(command, out)
        self.assertIn("e.g. pc start --no-pull", out)

    def test_skills_points_at_the_list_in_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            mine = Path(tmp) / "mine.json"
            mine.write_text('{"stages": [], "skills": []}', encoding="utf-8")
            with mock.patch.dict(os.environ, {"PC_SKILLS_FILE": str(mine)}):
                _, out, _ = run("skills", "--no-color")
        self.assertIn(f"Edit the list in {home_relative(mine)}", out)

    def test_malformed_skills_file_is_a_message_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            mine = Path(tmp) / "mine.json"
            mine.write_text('{"stages": null}', encoding="utf-8")
            with mock.patch.dict(os.environ, {"PC_SKILLS_FILE": str(mine)}):
                for command in (["skills"], ["skills", "apply"]):
                    with self.subTest(command):
                        code, _, err = run(*command)
                        self.assertEqual(code, 1)
                        self.assertIn(f"pc: {mine}: \"stages\" must be a list", err)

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

    def test_write_refuses_settings_that_are_not_an_object(self):
        for text in ("[1, 2]", "null", '"text"', "42"):
            with self.subTest(text=text):
                self.settings.write_text(text)
                code, _, err = run("skills", "apply", "--write",
                                   "--claude-dir", str(self.claude_dir))
                self.assertEqual(code, 1)
                self.assertIn(str(self.settings), err)
                self.assertIn("not a JSON object", err)
                self.assertNotIn("NoneType", err)
                self.assertEqual(self.settings.read_text(), text)
                self.assertEqual(list(self.claude_dir.glob("settings.json.bak-*")), [])

    def test_write_refuses_skill_overrides_that_are_not_an_object(self):
        text = '{"skillOverrides": ["retro"]}'
        self.settings.write_text(text)
        code, _, err = run("skills", "apply", "--write",
                           "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 1)
        self.assertIn("skillOverrides", err)
        self.assertEqual(self.settings.read_text(), text)



class NoGh:
    """Stands in for GhPullRequests, so `start` tests never call GitHub."""

    def for_repo(self, repo):
        return None

    def available(self):
        return False


class StartTestCase(GitRepoTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch("pc_cli.commands.start.GhPullRequests", NoGh)
        patcher.start()
        self.addCleanup(patcher.stop)


class StartTest(StartTestCase):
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

    def test_unreadable_folder_is_skipped_with_a_warning(self):
        self.clone("api")
        locked = self.dev / "locked"
        locked.mkdir()
        make_unreadable(self, locked)
        code, out, err = run("start", "--root", str(self.dev), "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("api", out)
        self.assertIn(f"pc: skipped {locked} (Permission denied)", err)

    def test_unreadable_root_is_an_error(self):
        make_unreadable(self, self.dev)
        code, out, err = run("start", "--root", str(self.dev))
        self.assertEqual((code, out), (1, ""))
        self.assertIn(f"can't read {self.dev}", err)

    def test_root_comes_from_env_var(self):
        self.clone("api")
        with mock.patch.dict(os.environ, {"PC_DEV_ROOT": str(self.dev)}):
            code, out, _ = run("start", "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("api", out)


class GstackInstallTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = Path(tempfile.mkdtemp())
        # Pretend every tool is installed unless a test says otherwise.
        patcher = mock.patch("pc_cli.commands.gstack.shutil.which", return_value="/usr/bin/x")
        self.which = patcher.start()
        self.addCleanup(patcher.stop)

    def test_missing_tools_stop_before_anything_runs(self):
        self.which.side_effect = lambda tool: None if tool in ("bun", "unzip") else "/x"
        with mock.patch("pc_cli.commands.gstack.run_step") as run_step:
            code, _, err = run("gstack", "install", "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 1)
        run_step.assert_not_called()
        self.assertIn("unzip", err)
        self.assertIn("sudo apt-get install -y unzip", err)

    def test_dry_run_still_reports_missing_tools(self):
        self.which.side_effect = lambda tool: None if tool in ("bun", "unzip") else "/x"
        code, out, err = run("gstack", "install", "--dry-run",
                             "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 0)
        self.assertIn("unzip", err)
        self.assertIn("git clone", out)

    def test_dry_run_prints_commands_and_runs_nothing(self):
        with mock.patch("pc_cli.commands.gstack.run_step") as run_step:
            code, out, _ = run("gstack", "install", "--dry-run",
                               "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 0)
        run_step.assert_not_called()
        self.assertIn("git clone", out)
        self.assertIn("./setup --yes --no-prefix --include", out)
        self.assertIn("design-review", out)

    def test_runs_each_step_and_points_to_apply(self):
        with mock.patch("pc_cli.commands.gstack.run_step", return_value=0) as run_step:
            code, out, _ = run("gstack", "install", "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 0)
        self.assertEqual(run_step.call_count, 4)
        self.assertIn("pc skills apply --write", out)

    def test_stops_at_first_failing_step(self):
        with mock.patch("pc_cli.commands.gstack.run_step", return_value=1) as run_step:
            code, _, err = run("gstack", "install", "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 1)
        self.assertEqual(run_step.call_count, 1)
        self.assertIn("failed", err)

    def test_refuses_a_gstack_folder_that_is_not_a_git_checkout(self):
        (self.claude_dir / "skills" / "gstack").mkdir(parents=True)
        with mock.patch("pc_cli.commands.gstack.run_step") as run_step:
            code, _, err = run("gstack", "install", "--claude-dir", str(self.claude_dir))
        self.assertEqual(code, 1)
        run_step.assert_not_called()
        self.assertIn("not a git checkout", err)


class ApplyHintsTest(unittest.TestCase):
    def test_missing_gstack_skills_say_how_to_install(self):
        claude_dir = Path(tempfile.mkdtemp())
        code, out, _ = run("skills", "apply", "--claude-dir", str(claude_dir))
        self.assertEqual(code, 0)
        self.assertIn("office-hours", out)
        self.assertIn("pc gstack install", out)



if __name__ == "__main__":
    unittest.main()


class StartBranchesTest(StartTestCase):
    def test_start_deletes_a_merged_branch_and_says_so(self):
        api = self.clone("api")
        start_branch(api, "feat/x")
        merge_on_remote(self.tmp, "feat/x")
        code, out, _ = run("start", "--root", str(self.dev), "--no-color")
        self.assertEqual(code, 0)
        self.assertIn("switched to main and deleted feat/x (merged into main)", out)
        self.assertIn("Deleted branches: api: feat/x", out)
        self.assertIn("Install the GitHub CLI", out)
        self.assertNotIn("feat/x", git(api, "branch"))

    def test_no_pull_keeps_the_merged_branch(self):
        api = self.clone("api")
        start_branch(api, "feat/x")
        merge_on_remote(self.tmp, "feat/x")
        code, out, _ = run("start", "--root", str(self.dev), "--no-pull", "--no-color")
        self.assertIn("would delete feat/x", out)
        self.assertIn("feat/x", git(api, "branch"))
