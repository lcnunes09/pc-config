"""Tests for loading and validating the skill catalog (claude/skills.json)."""
import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from pc_cli.catalog import (
    CatalogError, Skill, catalog_path, load_catalog, user_catalog_path, REPO_CATALOG)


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

    def test_rejects_a_file_with_the_wrong_structure(self):
        """Valid JSON of the wrong shape gets a message, never a traceback."""
        good = {"stages": ["Build"], "skills": [skill_entry()]}
        cases = {
            "a list instead of an object": ([], "must be an object"),
            "stages is null": ({**good, "stages": None}, '"stages" must be a list'),
            "stages is text": ({**good, "stages": "Build"}, '"stages" must be a list'),
            "a stage is a number": ({**good, "stages": ["Build", 1]}, '"stages" must be a list'),
            "skills is an object": ({**good, "skills": {}}, '"skills" must be a list'),
            "a skill is text": ({**good, "skills": ["qa"]}, r"skills\[0\]: must be an object"),
            "a field is a number": ({**good, "skills": [skill_entry(source=1)]},
                                    r"skills\[0\]: \"source\" must be text"),
            "enabled is text": ({**good, "skills": [skill_entry(enabled="false")]},
                                r"skills\[0\]: \"enabled\" must be true or false"),
            "install is a list": ({**good, "install": []}, '"install" must be an object'),
            "an install hint is a list": ({**good, "install": {"gstack": []}},
                                          '"install" must be an object'),
        }
        for name, (data, message) in cases.items():
            with self.subTest(name), self.assertRaisesRegex(CatalogError, message):
                load_catalog(write_catalog(data))

    def test_every_error_names_the_file(self):
        """There can be two lists, so the message says which one to fix."""
        path = write_catalog({"stages": ["Plan"], "skills": [skill_entry()]})
        with self.assertRaisesRegex(CatalogError, str(path)):
            load_catalog(path)

    def test_rejects_files_that_cannot_be_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(CatalogError, "can't be read"):
                load_catalog(Path(tmp))              # a folder, not a file
            binary = Path(tmp) / "skills.json"
            binary.write_bytes(b"\xff\xfe\x00")
            with self.assertRaisesRegex(CatalogError, "not valid UTF-8"):
                load_catalog(binary)

    def test_real_repo_catalog_is_valid(self):
        """Guards the real data file: a typo there fails CI, not your terminal."""
        catalog = load_catalog(REPO_CATALOG)
        self.assertEqual(len(catalog.skills), 20)
        off = [s.skill for s in catalog.skills if not s.enabled]
        self.assertEqual(off, ["ios-qa"])


class CatalogPathTest(unittest.TestCase):
    """Your own list lives outside the repo, so forks never commit it."""

    def test_user_file_sits_in_the_xdg_config_folder(self):
        self.assertEqual(user_catalog_path({"XDG_CONFIG_HOME": "/cfg"}, Path("/h")),
                         Path("/cfg/pc-config/skills.json"))
        self.assertEqual(user_catalog_path({}, Path("/h")),
                         Path("/h/.config/pc-config/skills.json"))

    def test_env_variable_names_any_file(self):
        self.assertEqual(user_catalog_path({"PC_SKILLS_FILE": "/x/mine.json"}, Path("/h")),
                         Path("/x/mine.json"))

    def test_uses_the_user_file_when_it_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            mine = Path(tmp) / "pc-config" / "skills.json"
            env = {"XDG_CONFIG_HOME": tmp}
            self.assertEqual(catalog_path(env, Path(tmp)), REPO_CATALOG)
            mine.parent.mkdir()
            mine.write_text("{}", encoding="utf-8")
            self.assertEqual(catalog_path(env, Path(tmp)), mine)

    def test_load_catalog_without_a_path_reads_the_user_file(self):
        data = {"stages": ["Build"], "skills": [skill_entry()]}
        with tempfile.TemporaryDirectory() as tmp:
            mine = Path(tmp) / "mine.json"
            mine.write_text(json.dumps(data), encoding="utf-8")
            with unittest.mock.patch.dict("os.environ", {"PC_SKILLS_FILE": str(mine)}):
                catalog = load_catalog()
        self.assertEqual([s.skill for s in catalog.skills], ["diagnosing-bugs"])


if __name__ == "__main__":
    unittest.main()
