"""Turns a Catalog into the text that `pc skills` prints.

Pure function, no file or terminal access: that keeps it trivial to test.
"""
from typing import List

from pc_cli.catalog import Catalog, Skill
from pc_cli.style import Style


def render_skills(catalog: Catalog, color: bool = True) -> str:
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
    lines.append(style.dim("Edit the list in claude/skills.json, then run: pc skills apply"))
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

