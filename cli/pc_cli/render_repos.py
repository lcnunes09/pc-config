"""Turns the RepoReports from repos.py into the text `start` prints.

Pure function, no git or terminal access, so it is easy to test. Each Outcome
maps to one icon, one colour and one sentence; adding an Outcome means adding
one row to OUTCOME_LOOK and one to _message, nothing else.
"""
from pathlib import Path
from typing import List

from pc_cli.branches import FLAGS, BranchAction, BranchResult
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


GH_HINT = ("Install the GitHub CLI (sudo apt install gh, then gh auth login) so "
           "squash-merged branches are tidied too.")


def needs_attention(report: RepoReport) -> bool:
    has_changes = report.status is not None and report.status.has_local_changes
    flagged = any(b.action in FLAGS for b in report.branches)
    return OUTCOME_LOOK[report.outcome][2] or has_changes or flagged


def render_repos(reports: List[RepoReport], root: Path, color: bool = True,
                 gh_available: bool = True) -> str:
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
        indent = " " * (4 + name_w + 2 + branch_w + 2)
        changes = _changes(report)
        if changes:
            lines.append(indent + style.paint("yellow", changes))
        for result in report.branches:
            colour = "yellow" if result.action in FLAGS else "dim"
            lines.append(indent + style.paint(colour, _branch_message(result)))
    lines.append("")
    lines.extend(_summary(names, reports, style))
    if attention:
        lines.append(style.bold("Needs you: ") + ", ".join(attention))
    else:
        lines.append(style.paint("green", "All clean. Nothing needs you."))
    if not gh_available:
        lines.append(style.dim(GH_HINT))
    return "\n".join(lines) + "\n"


def _summary(names: List[str], reports: List[RepoReport], style: Style) -> List[str]:
    """The two lists people asked for: what was deleted, and PRs to merge."""
    deleted = [f"{name}: {b.name}" for name, r in zip(names, reports)
               for b in r.branches
               if b.action in (BranchAction.DELETE, BranchAction.SWITCH_AND_DELETE)]
    open_prs = [(name, b.pr.url) for name, r in zip(names, reports)
                for b in r.branches if b.action is BranchAction.OPEN_PR and b.pr]
    lines = []
    if deleted:
        lines.append(style.bold("Deleted branches: ") + ", ".join(deleted))
    if open_prs:
        width = max(len(name) for name, _ in open_prs)
        lines.append(style.bold("PRs to review and merge:"))
        lines.extend(f"  {name:<{width}}  {url}" for name, url in open_prs)
    return lines


def _branch_message(result: BranchResult) -> str:
    name, action, pr = result.name, result.action, result.pr
    why = f"PR #{pr.number} merged" if pr and pr.merged else f"merged into {result.default}"
    if action is BranchAction.DELETE:
        return f"deleted {name} ({why})"
    if action is BranchAction.SWITCH_AND_DELETE:
        return f"switched to {result.default} and deleted {name} ({why})"
    if action is BranchAction.WOULD_DELETE:
        return f"would delete {name} ({why}; not deleted: --no-pull)"
    if action is BranchAction.OPEN_PR:
        return f"{name}: PR #{pr.number} is open, review and merge it: {pr.url}"
    if action is BranchAction.MERGED_HAS_CHANGES:
        return (f"{name}: {why}, but you have uncommitted changes; "
                "commit or stash them, then run again")
    if action is BranchAction.MERGED_EXTRA_COMMITS:
        return (f"{name}: has commits that aren't in PR #{pr.number} (merged); "
                "not deleted, check them")
    return f"couldn't tidy {name}: {result.error}"   # FAILED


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
