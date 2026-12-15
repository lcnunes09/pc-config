"""Tests for loading and validating the skill catalog (claude/skills.json)."""
import json
import tempfile
import unittest
from pathlib import Path

from pc_cli.catalog import CatalogError, Skill, load_catalog, REPO_CATALOG


def write_catalog(data: dict) -> Path:
    """Write a catalog dict to a temp file and return its path."""
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(data, tmp)
    tmp.close()
    return Path(tmp.name)


def skill_entry(**overrides) -> dict:
    entry = {
        "subject": "Debugging",
        "stage": "Build",
        "skill": "diagnosing-bugs",
        "source": "plugin:matt",
        "enabled": True,
        "what": "Finds bugs.",
        "example": "Why is this broken?",
    }
    entry.update(overrides)
    return entry


class SkillTest(unittest.TestCase):
    def test_plugin_skill_command_is_namespaced(self):
        skill = Skill(**skill_entry())
        self.assertEqual(skill.plugin, "matt")
        self.assertEqual(skill.command, "/matt:diagnosing-bugs")
        self.assertFalse(skill.is_local)

    def test_gstack_skill_is_a_plain_slash_command(self):
        skill = Skill(**skill_entry(skill="qa", source="gstack"))
        self.assertIsNone(skill.plugin)
        self.assertEqual(skill.command, "/qa")
        self.assertTrue(skill.is_local)

    def test_standalone_skill_is_local(self):
        skill = Skill(**skill_entry(skill="security-audit", source="standalone"))
        self.assertTrue(skill.is_local)


class LoadCatalogTest(unittest.TestCase):
    def test_loads_stages_and_skills(self):
        path = write_catalog({"stages": ["Build"], "skills": [skill_entry()]})
        catalog = load_catalog(path)
        self.assertEqual(catalog.stages, ["Build"])
        self.assertEqual(catalog.skills[0].skill, "diagnosing-bugs")

    def test_rejects_unknown_stage(self):
        path = write_catalog({"stages": ["Plan"], "skills": [skill_entry()]})
        with self.assertRaisesRegex(CatalogError, "unknown stage 'Build'"):
            load_catalog(path)

    def test_rejects_missing_field(self):
        entry = skill_entry()
        del entry["what"]
        path = write_catalog({"stages": ["Build"], "skills": [entry]})
        with self.assertRaisesRegex(CatalogError, "missing field"):
            load_catalog(path)

    def test_rejects_unknown_source(self):
        path = write_catalog(
            {"stages": ["Build"], "skills": [skill_entry(source="somewhere")]}
        )
        with self.assertRaisesRegex(CatalogError, "unknown source"):
            load_catalog(path)

    def test_rejects_duplicate_commands(self):
        path = write_catalog(
            {"stages": ["Build"], "skills": [skill_entry(), skill_entry()]}
        )
        with self.assertRaisesRegex(CatalogError, "listed twice"):
            load_catalog(path)

    def test_rejects_invalid_json(self):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        tmp.write("{not json")
        tmp.close()
        with self.assertRaisesRegex(CatalogError, "not valid JSON"):
            load_catalog(Path(tmp.name))

    def test_real_repo_catalog_is_valid(self):
        """Guards the real data file: a typo there fails CI, not your terminal."""
        catalog = load_catalog(REPO_CATALOG)
        self.assertEqual(len(catalog.skills), 20)
        off = [s.skill for s in catalog.skills if not s.enabled]
        self.assertEqual(off, ["ios-qa"])


if __name__ == "__main__":
    unittest.main()
