"""Tests for installing/updating gstack (the planning that decides what to run)."""
import tempfile
import unittest
from pathlib import Path

from pc_cli.catalog import Catalog, Skill
from pc_cli.gstack import GSTACK_REPO, gstack_includes, install_steps


def make_skill(skill, source="gstack", enabled=True) -> Skill:
    return Skill(subject=skill, stage="Build", skill=skill, source=source,
                 enabled=enabled, what="", example="")


class GstackIncludesTest(unittest.TestCase):
    def test_lists_enabled_gstack_skills_only(self):
        catalog = Catalog(stages=["Build"], skills=[
            make_skill("qa"),
            make_skill("ios-qa", enabled=False),
            make_skill("tdd", source="plugin:matt"),
        ])
        self.assertEqual(gstack_includes(catalog), ["qa"])

    def test_strips_the_gstack_prefix_from_names(self):
        """gstack's ship skill is *called* gstack-ship but its folder is ship."""
        catalog = Catalog(stages=["Build"], skills=[make_skill("gstack-ship")])
        self.assertEqual(gstack_includes(catalog), ["ship"])

    def test_keeps_gstack_upgrade_as_is(self):
        """gstack-upgrade is the one skill whose folder keeps the prefix."""
        catalog = Catalog(stages=["Build"], skills=[make_skill("gstack-upgrade")])
        self.assertEqual(gstack_includes(catalog), ["gstack-upgrade"])


class InstallStepsTest(unittest.TestCase):
    def setUp(self):
        self.skills_dir = Path(tempfile.mkdtemp())
        self.gstack_dir = self.skills_dir / "gstack"

    def test_fresh_install_clones_then_runs_setup(self):
        steps = install_steps(self.gstack_dir, ["qa", "ship"])
        self.assertEqual(steps[0].command[:2], ["git", "clone"])
        self.assertIn(GSTACK_REPO, steps[0].command)
        self.assertEqual(steps[0].command[-1], str(self.gstack_dir))
        self.assertEqual(steps[1].command,
                         ["./setup", "--yes", "--no-prefix", "--include", "qa,ship"])
        self.assertEqual(steps[1].cwd, self.gstack_dir)

    def test_existing_install_pulls_instead_of_cloning(self):
        (self.gstack_dir / ".git").mkdir(parents=True)
        steps = install_steps(self.gstack_dir, ["qa"])
        self.assertEqual(steps[0].command,
                         ["git", "-C", str(self.gstack_dir), "pull", "--ff-only"])
        self.assertEqual(steps[1].command[0], "./setup")


if __name__ == "__main__":
    unittest.main()
