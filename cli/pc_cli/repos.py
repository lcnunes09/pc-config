"""`start`: find your local repos, fetch them, pull when it's safe, report the rest.

The module is split into small pieces with one job each:

    find_repos(root)        which folders are git repos
    parse_status(text)      git's machine-readable status -> RepoStatus  (pure)
    decide(status, pull)    the "is it safe to pull?" policy -> Outcome  (pure)
    sync_repo(path, git)    runs the steps above against one real repo, after
                            tidying merged branches (branches.py)
    sync_all(paths, git)    does that for every repo, a few at a time

The pure functions hold all the rules, so most behaviour is tested without
touching git at all; sync_repo is tested against real temp repos.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, List, Optional

from pc_cli.branches import BranchAction, BranchResult, clean_branches
from pc_cli.git import GitError, GitRunner
from pc_cli.github import NoPullRequests, PullRequestSource

DEFAULT_DEPTH = 2  # ~/dev/<repo> and ~/dev/<group>/<repo>


@dataclass(frozen=True)
class RepoStatus:
    branch: Optional[str]     # None when HEAD is detached
    upstream: Optional[str]   # e.g. "origin/main"; None when nothing is tracked
    ahead: Optional[int]      # None when there is no upstream to compare with
    behind: Optional[int]
    changed: int              # tracked files modified, staged or in conflict
    untracked: int            # new files git doesn't know about yet

    @property
    def has_local_changes(self) -> bool:
        return self.changed > 0 or self.untracked > 0


class Outcome(Enum):
    UP_TO_DATE = "up to date"
    PULL = "pull"                         # decision only; becomes PULLED
    PULLED = "pulled"
    BEHIND = "behind"                     # --no-pull: report, don't touch
    BLOCKED_BY_CHANGES = "blocked by local changes"
    DIVERGED = "diverged"
    AHEAD = "ahead"
    NO_UPSTREAM = "no upstream"
    UPSTREAM_GONE = "upstream gone"
    DETACHED = "detached"
    FETCH_FAILED = "fetch failed"
    PULL_FAILED = "pull failed"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class RepoReport:
    path: Path
    outcome: Outcome
    status: Optional[RepoStatus] = None   # None only when UNREADABLE
    pulled: int = 0                       # commits brought in by the pull
    error: str = ""
    branches: List[BranchResult] = field(default_factory=list)  # cleaned or flagged


def _ignore(folder: Path, error: OSError) -> None:
    pass


def find_repos(root: Path, depth: int = DEFAULT_DEPTH,
               on_error: Callable[[Path, OSError], None] = _ignore) -> List[Path]:
    """Git repos under root, sorted. Hidden folders and symlinks are skipped,
    and we never look inside a repo (so vendored/nested repos aren't listed).

    A folder we may not read is skipped and reported through on_error(folder,
    error), so it can't stop us from finding the other repos."""
    try:
        folders = _subfolders(root)
    except FileNotFoundError:
        return []
    except OSError as exc:
        on_error(root, exc)
        return []
    found: List[Path] = []
    for folder in folders:
        try:
            is_repo = _is_repo(folder)
        except OSError as exc:
            on_error(folder, exc)
            continue
        if is_repo:
            found.append(folder)
        elif depth > 1:
            found.extend(find_repos(folder, depth - 1, on_error))
    return found


def _subfolders(folder: Path) -> List[Path]:
    with os.scandir(folder) as entries:
        return sorted(Path(e.path) for e in entries
                      if not e.name.startswith(".") and e.is_dir(follow_symlinks=False))


def _is_repo(folder: Path) -> bool:
    # stat() rather than exists(): exists() treats "not allowed to look" as an
    # error or as "no", depending on the Python version. .git is a folder, or a
    # file for worktrees.
    try:
        (folder / ".git").stat()
        return True
    except FileNotFoundError:
        return False


def parse_status(porcelain: str) -> RepoStatus:
    """Read `git status --porcelain=v2 --branch`, a format git keeps stable for
    scripts. Header lines start with '#', then one line per file:
    '1'/'2' changed or renamed, 'u' conflict, '?' untracked."""
    branch: Optional[str] = None
    upstream = None
    ahead = behind = None
    changed = untracked = 0
    for line in porcelain.splitlines():
        if line.startswith("# branch.head "):
            head = line[len("# branch.head "):]
            branch = None if head == "(detached)" else head
        elif line.startswith("# branch.upstream "):
            upstream = line[len("# branch.upstream "):]
        elif line.startswith("# branch.ab "):
            plus, minus = line[len("# branch.ab "):].split()
            ahead, behind = int(plus), -int(minus)
        elif line[:2] in ("1 ", "2 ", "u "):
            changed += 1
        elif line.startswith("? "):
            untracked += 1
    return RepoStatus(branch, upstream, ahead, behind, changed, untracked)


def decide(status: RepoStatus, pull: bool) -> Outcome:
    """The pull policy. We only ever fast-forward, and only when nothing local
    could be affected; anything else is reported for a human to handle."""
    if status.branch is None:
        return Outcome.DETACHED
    if status.upstream is None:
        return Outcome.NO_UPSTREAM
    if status.ahead is None or status.behind is None:
        return Outcome.UPSTREAM_GONE
    if status.behind == 0:
        return Outcome.AHEAD if status.ahead else Outcome.UP_TO_DATE
    if status.ahead:
        return Outcome.DIVERGED
    if status.changed:
        # Untracked files alone are fine: git refuses a fast-forward that would
        # overwrite one, so nothing can be lost.
        return Outcome.BLOCKED_BY_CHANGES
    return Outcome.PULL if pull else Outcome.BEHIND


def read_status(repo: Path, git: GitRunner) -> RepoStatus:
    return parse_status(git.run(repo, "status", "--porcelain=v2", "--branch"))


def sync_repo(repo: Path, git: GitRunner, pull: bool = True,
              prs: PullRequestSource = NoPullRequests()) -> RepoReport:
    """Fetch, tidy merged branches, then fast-forward if decide() says so.

    Branches come first on purpose: if I'm on a merged branch, we switch to
    main, and the pull step below then brings main up to date.
    Never raises for git problems: every failure becomes an Outcome, so one
    bad repo can't stop the run."""
    try:
        fetch_error = _fetch(repo, git)
        status = read_status(repo, git)
    except GitError as exc:
        return RepoReport(repo, Outcome.UNREADABLE, error=str(exc))
    if fetch_error:
        # Stale remote info: don't decide anything about branches from it.
        return RepoReport(repo, Outcome.FETCH_FAILED, status, error=fetch_error)

    branches = _clean_branches(repo, git, prs, status, pull)
    if any(b.action is BranchAction.SWITCH_AND_DELETE for b in branches):
        status = read_status(repo, git)

    outcome = decide(status, pull)
    if outcome is not Outcome.PULL:
        return RepoReport(repo, outcome, status, branches=branches)
    try:
        # merge --ff-only, not `git pull`: we already fetched, and this ignores
        # any pull.rebase setting, so it can only move the branch forward.
        git.run(repo, "merge", "--ff-only", "--quiet", "@{upstream}")
        return RepoReport(repo, Outcome.PULLED, read_status(repo, git),
                          pulled=status.behind or 0, branches=branches)
    except GitError as exc:
        return RepoReport(repo, Outcome.PULL_FAILED, status, error=str(exc),
                          branches=branches)


def _clean_branches(repo: Path, git: GitRunner, prs: PullRequestSource,
                    status: RepoStatus, pull: bool) -> List[BranchResult]:
    try:
        return clean_branches(repo, git, prs, current=status.branch,
                              current_has_changes=status.changed > 0, pull=pull)
    except GitError:
        return []   # can't list branches: skip tidying, the overview still works


def _fetch(repo: Path, git: GitRunner) -> str:
    """Fetch every remote. Returns an error message, or "" on success.
    A repo with no remote at all has nothing to fetch, which is not an error."""
    try:
        if git.run(repo, "remote").strip():
            # --prune drops remote branches deleted on GitHub (e.g. after a
            # merge), so their local branches show up as "gone".
            git.run(repo, "fetch", "--all", "--prune", "--quiet")
        return ""
    except GitError as exc:
        return str(exc)


def sync_all(repos: List[Path], git: GitRunner, pull: bool = True,
             prs: PullRequestSource = NoPullRequests(),
             workers: int = 8) -> List[RepoReport]:
    """sync_repo for each repo, several at once (fetching is mostly waiting
    on the network). Results come back in the same order as `repos`."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda repo: sync_repo(repo, git, pull, prs), repos))
