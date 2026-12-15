"""Tests for working out which local Claude Code skills to turn off."""
import tempfile
import unittest
from pathlib import Path

from pc_cli.catalog import Catalog, Skill
from pc_cli.overrides import (
    find_installed_skills,
    merge_overrides,
    plan_overrides,
)


def make_skill(skill, source="gstack", enabled=True) -> Skill:
    return Skill(subject=skill, stage="Build", skill=skill, source=source,
                 enabled=enabled, what="", example="")


def make_skills_dir(layout: dict) -> Path:
    """layout maps a relative folder to SKILL.md text (None = no SKILL.md)."""
    root = Path(tempfile.mkdtemp())
    for folder, text in layout.items():
        path = root / folder
        path.mkdir(parents=True)
        if text is not None:
            (path / "SKILL.md").write_text(text)
    return root


class FindInstalledSkillsTest(unittest.TestCase):
    def test_reads_name_from_frontmatter(self):
        root = make_skills_dir({"folder": "---\nname: qa\ndescription: x\n---\n"})
        self.assertEqual(find_installed_skills(root), {"qa"})

    def test_falls_back_to_folder_name(self):
        root = make_skills_dir({"review": "# no frontmatter\n"})
        self.assertEqual(find_installed_skills(root), {"review"})

    def test_finds_skills_one_level_down(self):
        """gstack keeps its skills inside ~/.claude/skills/gstack/<skill>/."""
        root = make_skills_dir({"gstack": None, "gstack/ship": "---\nname: ship\n---\n"})
        self.assertEqual(find_installed_skills(root), {"ship"})

    def test_missing_folder_means_no_skills(self):
        self.assertEqual(find_installed_skills(Path("/does/not/exist")), set())


class PlanOverridesTest(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog(
            stages=["Build"],
            skills=[
                make_skill("qa"),
                make_skill("ios-qa", enabled=False),
                make_skill("tdd", source="plugin:matt"),
            ],
        )

    def test_turns_off_installed_skills_that_are_not_kept(self):
        plan = plan_overrides(self.catalog, {"qa", "retro", "canary"})
        self.assertEqual(plan.overrides["retro"], "off")
        self.assertEqual(plan.overrides["canary"], "off")

    def test_keeps_listed_skills_on(self):
        plan = plan_overrides(self.catalog, {"qa"})
        self.assertEqual(plan.overrides["qa"], "on")

    def test_listed_but_disabled_skill_is_off(self):
        plan = plan_overrides(self.catalog, {"ios-qa"})
        self.assertEqual(plan.overrides["ios-qa"], "off")

    def test_reports_kept_skills_that_are_not_installed(self):
        plan = plan_overrides(self.catalog, set())
        self.assertEqual(plan.missing, ["qa"])

    def test_plugin_skills_are_left_to_plugin_settings(self):
        plan = plan_overrides(self.catalog, {"qa"})
        self.assertNotIn("tdd", plan.overrides)
        self.assertEqual(plan.plugins, ["matt"])


class MergeOverridesTest(unittest.TestCase):
    def test_keeps_unrelated_settings(self):
        settings = {"model": "opus", "skillOverrides": {"old": "off"}}
        merged = merge_overrides(settings, {"retro": "off"})
        self.assertEqual(merged["model"], "opus")
        self.assertEqual(merged["skillOverrides"], {"old": "off", "retro": "off"})

    def test_does_not_mutate_input(self):
        settings = {"skillOverrides": {"old": "off"}}
        merge_overrides(settings, {"retro": "off"})
        self.assertEqual(settings, {"skillOverrides": {"old": "off"}})


if __name__ == "__main__":
    unittest.main()
