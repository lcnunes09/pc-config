"""Tests for the text that `pc skills` prints."""
import unittest
from pathlib import Path

from pc_cli.catalog import Catalog, Skill
from pc_cli.render import edit_hint, render_skills


def make_skill(**overrides) -> Skill:
    fields = {
        "subject": "Debugging",
        "stage": "Build",
        "skill": "diagnosing-bugs",
        "source": "plugin:matt",
        "enabled": True,
        "what": "Finds bugs.",
        "example": "Why is this broken?",
    }
    fields.update(overrides)
    return Skill(**fields)


class RenderSkillsTest(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog(
            stages=["Plan", "Build", "Ship"],
            skills=[
                make_skill(),
                make_skill(subject="Test an idea", stage="Plan",
                           skill="office-hours", source="gstack"),
                make_skill(subject="iOS", stage="Build", skill="ios-qa",
                           source="gstack", enabled=False),
            ],
        )

    def test_groups_follow_stage_order(self):
        out = render_skills(self.catalog, color=False)
        self.assertLess(out.index("PLAN"), out.index("BUILD"))

    def test_empty_stage_is_not_printed(self):
        out = render_skills(self.catalog, color=False)
        self.assertNotIn("SHIP", out)

    def test_shows_subject_command_description_and_example(self):
        out = render_skills(self.catalog, color=False)
        self.assertIn("Debugging", out)
        self.assertIn("/matt:diagnosing-bugs", out)
        self.assertIn("Finds bugs.", out)
        self.assertIn('Try: "Why is this broken?"', out)

    def test_marks_disabled_skills(self):
        out = render_skills(self.catalog, color=False)
        self.assertIn("/ios-qa  (off)", out)

    def test_no_ansi_codes_when_color_is_off(self):
        out = render_skills(self.catalog, color=False)
        self.assertNotIn("\033[", out)

    def test_ends_with_the_edit_hint(self):
        out = render_skills(self.catalog, color=False, hint="Edit it here.")
        self.assertTrue(out.endswith("\nEdit it here.\n"))


class EditHintTest(unittest.TestCase):
    """The hint names the list in use, never one that has no effect."""

    STARTER = Path("/repo/claude/skills.json")
    MINE = Path("/cfg/pc-config/skills.json")

    def test_your_own_list_is_the_one_to_edit(self):
        hint = edit_hint(used=self.MINE, mine=self.MINE)
        self.assertIn(f"Edit the list in {self.MINE}", hint)
        self.assertIn("pc skills apply", hint)

    def test_starter_list_is_copied_not_edited(self):
        hint = edit_hint(used=self.STARTER, mine=self.MINE)
        self.assertIn(f"copy {self.STARTER} to {self.MINE}", hint)
        self.assertIn("edit the copy", hint)


if __name__ == "__main__":
    unittest.main()
