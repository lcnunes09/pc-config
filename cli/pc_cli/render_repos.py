"""Turns the RepoReports from repos.py into the text `start` prints.

Pure function, no git or terminal access, so it is easy to test. Each Outcome
maps to one icon, one colour and one sentence; adding an Outcome means adding
one row to OUTCOME_LOOK and one to _message, nothing else.
"""
from pathlib import Path
from typing import List

from pc_cli.repos import Outcome, RepoReport
from pc_cli.style import Style

# outcome -> (icon, colour, needs the user's attention?)
OUTCOME_LOOK = {
    Outcome.UP_TO_DATE: ("✓", "green", False),
    Outcome.PULLED: ("↓", "cyan", False),
    Outcome.NO_UPSTREAM: ("·", "dim", False),
    Outcome.BEHIND: ("↓", "yellow", True),
    Outcome.AHEAD: ("↑", "yellow", True),
    Outcome.BLOCKED_BY_CHANGES: ("!", "yellow", True),
    Outcome.DIVERGED: ("!", "yellow", True),
    Outcome.UPSTREAM_GONE: ("!", "yellow", True),
    Outcome.DETACHED: ("!", "yellow", True),
    Outcome.FETCH_FAILED: ("✗", "red", True),
    Outcome.PULL_FAILED: ("✗", "red", True),
    Outcome.UNREADABLE: ("✗", "red", True),
}


def needs_attention(report: RepoReport) -> bool:
    has_changes = report.status is not None and report.status.has_local_changes
    return OUTCOME_LOOK[report.outcome][2] or has_changes


def render_repos(reports: List[RepoReport], root: Path, color: bool = True) -> str:
    style = Style(color)
    shown_root = _home_relative(root)
    if not reports:
        return f"No git repos found in {shown_root}.\n"

    names = [_name(r.path, root) for r in reports]
    branches = [_branch(r) for r in reports]
    name_w, branch_w = max(map(len, names)), max(map(len, branches))
    pulled = sum(r.outcome is Outcome.PULLED for r in reports)
    attention = [n for n, r in zip(names, reports) if needs_attention(r)]

    lines = [style.bold(f"Repos in {shown_root}") + style.dim(
        f"  {len(reports)} checked, {pulled} pulled, {len(attention)} need you"), ""]
    for name, branch, report in zip(names, branches, reports):
        icon, colour, _ = OUTCOME_LOOK[report.outcome]
        lines.append(f"  {style.paint(colour, icon)} {name:<{name_w}}  "
                     f"{style.dim(f'{branch:<{branch_w}}')}  {_message(report)}")
        changes = _changes(report)
        if changes:
            indent = " " * (4 + name_w + 2 + branch_w + 2)
            lines.append(indent + style.paint("yellow", changes))
    lines.append("")
    if attention:
        lines.append(style.bold("Needs you: ") + ", ".join(attention))
    else:
        lines.append(style.paint("green", "All clean. Nothing needs you."))
    return "\n".join(lines) + "\n"


def _message(report: RepoReport) -> str:
    status, outcome = report.status, report.outcome
    if outcome is Outcome.UP_TO_DATE:
        return "up to date"
    if outcome is Outcome.PULLED:
        return f"pulled {_commits(report.pulled)}"
    if outcome is Outcome.BEHIND:
        return f"{_commits(status.behind)} on the remote (not pulled: --no-pull)"
    if outcome is Outcome.BLOCKED_BY_CHANGES:
        return (f"{_commits(status.behind)} not pulled: "
                "commit or stash your changes, then pull")
    if outcome is Outcome.DIVERGED:
        return (f"diverged ({status.ahead} local, {status.behind} remote): "
                "merge or rebase by hand")
    if outcome is Outcome.AHEAD:
        return f"{_commits(status.ahead, 'commit')} not pushed yet"
    if outcome is Outcome.NO_UPSTREAM:
        return "no upstream branch (local only)"
    if outcome is Outcome.UPSTREAM_GONE:
        return f"{status.upstream} was deleted on the remote"
    if outcome is Outcome.DETACHED:
        return "detached HEAD (not on a branch)"
    return f"{outcome.value}: {report.error}"   # the three failure outcomes


def _changes(report: RepoReport) -> str:
    status = report.status
    if status is None or not status.has_local_changes:
        return ""
    parts = []
    if status.changed:
        parts.append(f"{status.changed} changed")
    if status.untracked:
        parts.append(f"{status.untracked} untracked")
    return "uncommitted: " + ", ".join(parts)


def _commits(count: int, noun: str = "new commit") -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _branch(report: RepoReport) -> str:
    if report.status is None:
        return "?"
    return report.status.branch or "(detached)"


def _name(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _home_relative(path: Path) -> str:
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)
