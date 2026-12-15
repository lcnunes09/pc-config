"""Turns a Catalog into the text that `pc skills` prints.

Pure function, no file or terminal access: that keeps it trivial to test.
"""
from typing import List

from pc_cli.catalog import Catalog, Skill

BOLD, DIM, CYAN, RESET = "\033[1m", "\033[2m", "\033[36m", "\033[0m"


def render_skills(catalog: Catalog, color: bool = True) -> str:
    style = _Style(color)
    lines: List[str] = [
        style.bold("Claude skills I keep"),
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


def _render_one(skill: Skill, style: "_Style") -> List[str]:
    status = "" if skill.enabled else "  (off)"
    return [
        f"  {skill.subject}",
        f"    {style.cyan(skill.command)}{status}  {skill.what}",
        f"    {style.dim('Try: ' + _quoted(skill.example))}",
    ]


def _quoted(text: str) -> str:
    return f'"{text}"'


class _Style:
    """Wraps text in ANSI colour codes, or leaves it alone when colour is off."""

    def __init__(self, enabled: bool):
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f"{code}{text}{RESET}" if self.enabled else text

    def bold(self, text: str) -> str:
        return self._wrap(BOLD, text)

    def dim(self, text: str) -> str:
        return self._wrap(DIM, text)

    def cyan(self, text: str) -> str:
        return self._wrap(CYAN, text)
