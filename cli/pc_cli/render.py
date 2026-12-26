"""Turns a Catalog into the text that `pc skills` prints.

Pure functions, no file or terminal access: that keeps them trivial to test.
"""
from pathlib import Path
from typing import List

from pc_cli.catalog import Catalog, Skill
from pc_cli.paths import home_relative
from pc_cli.style import Style


def edit_hint(used: Path, mine: Path) -> str:
    """How to change the list: `used` is the file being shown, `mine` is where
    a personal list goes. The repo's starter list is copied, never edited in
    place, so personal choices stay out of git."""
    if used == mine:
        return f"Edit the list in {home_relative(used)}, then run: pc skills apply"
    return (f"This is the starter list. To change it, copy {home_relative(used)} to "
            f"{home_relative(mine)}, edit the copy, then run: pc skills apply")


def render_skills(catalog: Catalog, color: bool = True, hint: str = "") -> str:
    style = Style(color)
    lines: List[str] = [
        style.bold("Claude skills to keep"),
        style.dim("Type the command in Claude Code, or just ask in plain words."),
        "",
    ]
    for stage in catalog.stages:
        in_stage = [s for s in catalog.skills if s.stage == stage]
        if not in_stage:
            continue
        lines.append(style.bold(stage.upper()))
        for skill in in_stage:
            lines.extend(_render_one(skill, style))
        lines.append("")
    if hint:
        lines.append(style.dim(hint))
    return "\n".join(lines) + "\n"


def _render_one(skill: Skill, style: Style) -> List[str]:
    status = "" if skill.enabled else "  (off)"
    return [
        f"  {skill.subject}",
        f"    {style.cyan(skill.command)}{status}  {skill.what}",
        f"    {style.dim('Try: ' + _quoted(skill.example))}",
    ]


def _quoted(text: str) -> str:
    return f'"{text}"'

