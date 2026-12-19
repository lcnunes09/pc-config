"""Tests for installing/updating gstack (the planning that decides what to run)."""
import tempfile
import unittest
from pathlib import Path

from pc_cli.catalog import Catalog, Skill
from pc_cli.gstack import (
    GSTACK_REPO, PATCH_FILE, gstack_includes, install_steps, missing_prerequisites)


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
        setup = [s for s in steps if s.command[0] == "./setup"][0]
        self.assertEqual(setup.command,
                         ["./setup", "--yes", "--no-prefix", "--include", "qa,ship"])
        self.assertEqual(setup.cwd, self.gstack_dir)

    def test_existing_install_pulls_instead_of_cloning(self):
        (self.gstack_dir / ".git").mkdir(parents=True)
        steps = install_steps(self.gstack_dir, ["qa"])
        pull = ["git", "-C", str(self.gstack_dir), "pull", "--ff-only"]
        self.assertIn(pull, [s.command for s in steps])
        self.assertEqual(steps[0].command[3], "checkout")  # reset before pull
        self.assertLess([s.command for s in steps].index(pull),
                        [s.command[0] for s in steps].index("./setup"))

    def test_patch_is_applied_after_setup_and_never_blocks_the_install(self):
        steps = install_steps(self.gstack_dir, ["qa"])
        names = [s.description for s in steps]
        apply_i = next(i for i, s in enumerate(steps) if s.command[3:4] == ["apply"])
        setup_i = next(i for i, s in enumerate(steps) if s.command[0] == "./setup")
        self.assertGreater(apply_i, setup_i)
        self.assertTrue(steps[apply_i].optional)
        self.assertEqual(steps[-1].command, ["bun", "run", "gen:skill-docs"])
        self.assertTrue(PATCH_FILE.exists(), names)


if __name__ == "__main__":
    unittest.main()


class MissingPrerequisitesTest(unittest.TestCase):
    """gstack's setup needs git, plus curl/sha256sum/unzip if it must fetch Bun."""

    @staticmethod
    def which_from(available):
        return lambda tool: f"/usr/bin/{tool}" if tool in available else None

    def test_nothing_missing(self):
        which = self.which_from({"git", "bun"})
        self.assertEqual(missing_prerequisites(which), [])

    def test_git_is_always_required(self):
        which = self.which_from({"bun"})
        self.assertEqual([r.name for r in missing_prerequisites(which)], ["git"])

    def test_bun_download_tools_needed_only_without_bun(self):
        which = self.which_from({"git", "curl", "sha256sum"})
        missing = missing_prerequisites(which)
        self.assertEqual([r.name for r in missing], ["unzip"])
        self.assertEqual(missing[0].apt_package, "unzip")

    def test_shasum_counts_as_sha256sum(self):
        which = self.which_from({"git", "curl", "shasum", "unzip"})
        self.assertEqual(missing_prerequisites(which), [])
