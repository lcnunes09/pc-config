"""Works out which local Claude Code skills to switch on or off.

Claude Code reads `skillOverrides` from ~/.claude/settings.json. Each key is a
skill name and the value is "on" or "off". It only works for skills that live
as folders in ~/.claude/skills (gstack and standalone skills). Plugin skills
ignore it: a plugin is switched on or off as a whole.

Everything here is a pure function except `find_installed_skills`, which only
reads folders. Writing the file is left to commands/skills.py.
"""
import copy
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set

from pc_cli.catalog import Catalog

NAME_LINE = re.compile(r"^name:\s*['\"]?([^'\"\n]+?)['\"]?\s*$", re.MULTILINE)


@dataclass(frozen=True)
class OverridePlan:
    overrides: Dict[str, str]  # skill name -> "on" / "off"
    missing: List[str]         # kept local skills that are not installed
    plugins: List[str]         # plugins that must stay enabled


def find_installed_skills(skills_dir: Path) -> Set[str]:
    """Names of skills in skills_dir, looking one folder deep (for gstack)."""
    if not skills_dir.is_dir():
        return set()
    names = set()
    for skill_md in list(skills_dir.glob("*/SKILL.md")) + list(skills_dir.glob("*/*/SKILL.md")):
        names.add(_skill_name(skill_md))
    return names


def _skill_name(skill_md: Path) -> str:
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    if text.startswith("---"):
        frontmatter = text.split("---", 2)[1]
        match = NAME_LINE.search(frontmatter)
        if match:
            return match.group(1).strip()
    return skill_md.parent.name


def plan_overrides(catalog: Catalog, installed: Set[str]) -> OverridePlan:
    local = [s for s in catalog.skills if s.is_local]
    keep = {s.skill for s in local if s.enabled}

    overrides = {name: ("on" if name in keep else "off") for name in installed}
    # A listed-but-off skill (ios-qa) is written as "off" even before it is
    # installed, so installing it later doesn't quietly turn it on.
    for skill in local:
        if not skill.enabled:
            overrides[skill.skill] = "off"

    missing = sorted(keep - installed)
    plugins = sorted({s.plugin for s in catalog.skills if s.plugin and s.enabled})
    return OverridePlan(overrides=dict(sorted(overrides.items())), missing=missing, plugins=plugins)


def merge_overrides(settings: dict, overrides: Dict[str, str]) -> dict:
    """Return a copy of settings with overrides added; other keys untouched."""
    merged = copy.deepcopy(settings)
    current = merged.setdefault("skillOverrides", {})
    current.update(overrides)
    return merged
