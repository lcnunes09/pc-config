"""The skill catalog: the one list of Claude skills to keep.

The repo ships a starter list in claude/skills.json. Your own list goes in
~/.config/pc-config/skills.json (or the file PC_SKILLS_FILE names), outside
the repo, so a fork never has to commit personal choices. When that file
exists it replaces the starter list. This module is the only code that reads
either file. Everything else (printing, applying settings) works on the typed
`Catalog` it returns, so a change to the file format touches one place.
"""
import json
import os
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Dict, List, Mapping, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
REPO_CATALOG = REPO_ROOT / "claude" / "skills.json"
SKILLS_FILE_ENV = "PC_SKILLS_FILE"


def user_catalog_path(env: Mapping[str, str] = os.environ,
                      home: Optional[Path] = None) -> Path:
    """Where your own list lives: $PC_SKILLS_FILE, else the XDG config folder."""
    if env.get(SKILLS_FILE_ENV):
        return Path(env[SKILLS_FILE_ENV]).expanduser()
    config = env.get("XDG_CONFIG_HOME") or str((home or Path.home()) / ".config")
    return Path(config) / "pc-config" / "skills.json"


def catalog_path(env: Mapping[str, str] = os.environ, home: Optional[Path] = None) -> Path:
    """Your own list if you named one or it exists, else the repo's starter list."""
    mine = user_catalog_path(env, home)
    return mine if env.get(SKILLS_FILE_ENV) or mine.is_file() else REPO_CATALOG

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
    # source -> how to install a missing local skill from it ("pc gstack install")
    install_hints: Dict[str, str] = field(default_factory=dict)

    def install_hint(self, skill: Skill) -> str:
        return self.install_hints.get(skill.source, "install it into ~/.claude/skills")

    def find(self, name: str) -> Optional[Skill]:
        return next((s for s in self.skills if s.skill == name), None)


REQUIRED_FIELDS = [f.name for f in fields(Skill)]


def load_catalog(path: Optional[Path] = None) -> Catalog:
    # Resolved per call, not at import, so a new user file is picked up at once.
    path = catalog_path() if path is None else path
    try:
        return _parse_catalog(_read_json(Path(path)))
    except CatalogError as exc:
        # There can be two lists (starter and yours), so always say which one.
        raise CatalogError(f"{path}: {exc}") from None


def _read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CatalogError("file not found") from None
    except OSError as exc:
        raise CatalogError(f"can't be read ({exc.strerror})") from None
    except UnicodeDecodeError:
        raise CatalogError("not valid UTF-8 text") from None
    except json.JSONDecodeError as exc:
        raise CatalogError(f"not valid JSON ({exc})") from None


def _parse_catalog(data: object) -> Catalog:
    """Check the shape first, so the rest of the code can trust the types."""
    if not isinstance(data, dict):
        raise CatalogError('must be an object with "stages" and "skills"')
    stages = data.get("stages", [])
    if not _is_list_of_text(stages):
        raise CatalogError('"stages" must be a list of names')
    entries = data.get("skills", [])
    if not isinstance(entries, list):
        raise CatalogError('"skills" must be a list')

    skills = [_parse_skill(entry, i, stages) for i, entry in enumerate(entries)]
    _check_no_duplicates(skills)
    return Catalog(stages=stages, skills=skills,
                   install_hints=_parse_install_hints(data.get("install", {})))


def _is_list_of_text(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _parse_install_hints(install: object) -> Dict[str, str]:
    problem = CatalogError('"install" must be an object of source names and instructions')
    if not isinstance(install, dict):
        raise problem
    hints = {k: v for k, v in install.items() if not k.startswith("_")}  # "_comment"
    if not all(isinstance(v, str) for v in hints.values()):
        raise problem
    return hints


def _parse_skill(entry: object, index: int, stages: List[str]) -> Skill:
    where = f"skills[{index}]"
    if not isinstance(entry, dict):
        raise CatalogError(f"{where}: must be an object")
    missing = [name for name in REQUIRED_FIELDS if name not in entry]
    if missing:
        raise CatalogError(f"{where}: missing field(s) {', '.join(missing)}")

    for f in fields(Skill):
        if not isinstance(entry[f.name], f.type):
            wanted = "true or false" if f.type is bool else "text"
            raise CatalogError(f'{where}: "{f.name}" must be {wanted}')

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
