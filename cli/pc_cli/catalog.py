"""The skill catalog: the one list of Claude skills I keep.

The data lives in claude/skills.json. This module is the only code that reads
that file. Everything else (printing, applying settings) works on the typed
`Catalog` it returns, so a change to the file format touches one place.
"""
import json
from dataclasses import dataclass, fields
from pathlib import Path
from typing import List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
REPO_CATALOG = REPO_ROOT / "claude" / "skills.json"

# Where a skill comes from decides how it is invoked and how it is turned off:
# - "gstack" and "standalone" skills are folders in ~/.claude/skills, invoked as
#   /<skill> and switched off with `skillOverrides` in settings.json.
# - "plugin:<name>" skills ship inside a plugin, are invoked as /<name>:<skill>,
#   and can only be switched off together with their whole plugin.
LOCAL_SOURCES = ("gstack", "standalone")
PLUGIN_PREFIX = "plugin:"


class CatalogError(Exception):
    """The catalog file is missing, malformed, or inconsistent."""


@dataclass(frozen=True)
class Skill:
    subject: str
    stage: str
    skill: str
    source: str
    enabled: bool
    what: str
    example: str

    @property
    def plugin(self) -> Optional[str]:
        if self.source.startswith(PLUGIN_PREFIX):
            return self.source[len(PLUGIN_PREFIX):]
        return None

    @property
    def is_local(self) -> bool:
        return self.source in LOCAL_SOURCES

    @property
    def command(self) -> str:
        """What you type in Claude Code to run the skill."""
        if self.plugin:
            return f"/{self.plugin}:{self.skill}"
        return f"/{self.skill}"


@dataclass(frozen=True)
class Catalog:
    stages: List[str]
    skills: List[Skill]


REQUIRED_FIELDS = [f.name for f in fields(Skill)]


def load_catalog(path: Path = REPO_CATALOG) -> Catalog:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CatalogError(f"{path}: file not found")
    except json.JSONDecodeError as exc:
        raise CatalogError(f"{path}: not valid JSON ({exc})")

    stages = data.get("stages", [])
    skills = [_parse_skill(entry, i, stages) for i, entry in enumerate(data.get("skills", []))]
    _check_no_duplicates(skills)
    return Catalog(stages=stages, skills=skills)


def _parse_skill(entry: dict, index: int, stages: List[str]) -> Skill:
    where = f"skills[{index}]"
    missing = [name for name in REQUIRED_FIELDS if name not in entry]
    if missing:
        raise CatalogError(f"{where}: missing field(s) {', '.join(missing)}")

    skill = Skill(**{name: entry[name] for name in REQUIRED_FIELDS})
    if skill.stage not in stages:
        raise CatalogError(f"{where}: unknown stage '{skill.stage}' (add it to \"stages\")")
    if not (skill.is_local or skill.plugin):
        raise CatalogError(
            f"{where}: unknown source '{skill.source}' "
            f"(use gstack, standalone or plugin:<name>)"
        )
    return skill


def _check_no_duplicates(skills: List[Skill]) -> None:
    seen = set()
    for skill in skills:
        if skill.command in seen:
            raise CatalogError(f"{skill.command} is listed twice")
        seen.add(skill.command)
