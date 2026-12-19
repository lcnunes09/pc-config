"""Delete local branches that are already merged, without ever losing work.

Same shape as repos.py: gather facts with git, then one pure function decides.

    parse_branches(text)       `git for-each-ref` output -> LocalBranch list  (pure)
    decide_branch(facts, ...)  the whole delete policy -> BranchAction        (pure)
    clean_branches(repo, ...)  gathers facts, applies the decisions

How "merged" is proven, strongest first:
  1. GitHub says the branch's PR is MERGED, and every commit on my local branch
     is in that PR (my tip is the PR's last commit, or an earlier one). This
     catches squash merges, which plain git can't see.
  2. GitHub says the PR is MERGED, my branch has commits made after it, but
     those changes are already on main too (say, merged through a second PR):
     merging my branch into main now would not change a single file.
  3. Without PR info: the branch was pushed, its remote branch is now deleted
     ("gone"), and all its commits are already in main (a normal merge).
A branch that was never pushed is new work, not merged work, so it is kept even
when it has no commits of its own yet.
"""
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional

from pc_cli.git import GitError, GitRunner
from pc_cli.github import PullRequest, PullRequestSource

BRANCH_FORMAT = "%(refname:short)%09%(objectname)%09%(upstream:short)%09%(upstream:track)"


@dataclass(frozen=True)
class LocalBranch:
    name: str
    tip: str                    # commit id the branch points at
    upstream: Optional[str]     # e.g. "origin/feat/x"; None if never pushed
    upstream_gone: bool         # pushed once, but deleted on the remote since


@dataclass(frozen=True)
class BranchFacts:
    branch: LocalBranch
    is_current: bool
    is_default: bool            # main/master: never deleted
    pr: Optional[PullRequest]
    tip_in_pr: bool             # every local commit is part of the PR
    in_default: bool            # every local commit is already in origin/main
    content_in_default: bool = False  # merging it into origin/main changes nothing


class BranchAction(Enum):
    KEEP = "keep"
    DELETE = "deleted"
    SWITCH_AND_DELETE = "switched away and deleted"
    WOULD_DELETE = "would delete"
    OPEN_PR = "open PR"
    MERGED_HAS_CHANGES = "merged, but uncommitted changes"
    MERGED_EXTRA_COMMITS = "merged, but has newer commits"
    FAILED = "failed"


# Actions that are only a report: they never change anything in the repo.
FLAGS = {BranchAction.OPEN_PR, BranchAction.MERGED_HAS_CHANGES,
         BranchAction.MERGED_EXTRA_COMMITS, BranchAction.FAILED}


@dataclass(frozen=True)
class BranchResult:
    name: str
    action: BranchAction
    pr: Optional[PullRequest] = None
    default: str = ""           # where we switched to, for the message
    error: str = ""


def parse_branches(text: str) -> List[LocalBranch]:
    branches = []
    for line in text.splitlines():
        if not line.strip():
            continue
        name, tip, upstream, track = (line.split("\t") + ["", "", ""])[:4]
        branches.append(LocalBranch(name, tip, upstream or None, track == "[gone]"))
    return branches


def decide_branch(facts: BranchFacts, current_has_changes: bool,
                  pull: bool) -> BranchAction:
    if facts.is_default:
        return BranchAction.KEEP
    pr = facts.pr
    merged_by_pr = pr is not None and pr.merged and (
        facts.tip_in_pr or facts.content_in_default)
    merged_by_git = facts.in_default and facts.branch.upstream_gone
    if not (merged_by_pr or merged_by_git):
        if pr is not None and pr.merged and not facts.in_default:
            return BranchAction.MERGED_EXTRA_COMMITS
        if facts.is_current and pr is not None and pr.open:
            return BranchAction.OPEN_PR
        return BranchAction.KEEP
    if not pull:
        return BranchAction.WOULD_DELETE
    if not facts.is_current:
        return BranchAction.DELETE
    # Untracked files alone are fine: git refuses a switch that would
    # overwrite one. Edits to tracked files would be carried along or block
    # the switch, so we leave those for the person.
    if current_has_changes:
        return BranchAction.MERGED_HAS_CHANGES
    return BranchAction.SWITCH_AND_DELETE


def default_branch(repo: Path, git: GitRunner) -> Optional[str]:
    """"main" (or whatever origin/HEAD points to); None if it can't be told."""
    try:
        ref = git.run(repo, "symbolic-ref", "--quiet", "--short",
                      "refs/remotes/origin/HEAD").strip()
        if ref.startswith("origin/"):
            return ref[len("origin/"):]
    except GitError:
        pass
    for name in ("main", "master"):
        if git.succeeds(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{name}"):
            return name
    return None


def clean_branches(repo: Path, git: GitRunner, prs: PullRequestSource,
                   current: Optional[str], current_has_changes: bool,
                   pull: bool) -> List[BranchResult]:
    """Apply decide_branch to every local branch. Returns only branches that
    were changed or need the person; quiet "keep" decisions are left out."""
    default = default_branch(repo, git)
    if default is None:
        return []
    by_branch = prs.for_repo(repo) or {}
    branches = parse_branches(git.run(repo, "for-each-ref", f"--format={BRANCH_FORMAT}",
                                      "refs/heads"))
    results = []
    for branch in branches:
        facts = _facts(repo, git, branch, by_branch.get(branch.name), current, default)
        action = decide_branch(facts, current_has_changes, pull)
        if action is BranchAction.KEEP:
            continue
        results.append(_apply(repo, git, branch.name, action, facts.pr, default))
    return results


def _facts(repo: Path, git: GitRunner, branch: LocalBranch, pr: Optional[PullRequest],
           current: Optional[str], default: str) -> BranchFacts:
    is_default = branch.name == default
    tip_in_pr = pr is not None and (
        branch.tip == pr.head_sha
        # Fails (-> False) if the commit isn't here: then we can't prove it.
        or git.succeeds(repo, "merge-base", "--is-ancestor", branch.tip, pr.head_sha))
    in_default = not is_default and git.succeeds(
        repo, "merge-base", "--is-ancestor", branch.tip, f"refs/remotes/origin/{default}")
    # Only asked when it can matter: the PR is merged but the commits differ.
    content_in_default = (pr is not None and pr.merged and not tip_in_pr
                          and not is_default and _merge_changes_nothing(
                              repo, git, branch.tip, f"refs/remotes/origin/{default}"))
    return BranchFacts(branch, branch.name == current, is_default, pr, tip_in_pr,
                       in_default, content_in_default)


def _merge_changes_nothing(repo: Path, git: GitRunner, tip: str, target: str) -> bool:
    """True if merging `tip` into `target` would leave target's files exactly
    as they are, i.e. every change on the branch is already there.

    `git merge-tree --write-tree` does the merge in memory (no checkout, no
    files touched) and prints the resulting tree. Any doubt counts as "no":
    a conflict, a git older than 2.38 that lacks the option, or any error."""
    try:
        merged = git.run(repo, "merge-tree", "--write-tree", target, tip).split()
        current = git.run(repo, "rev-parse", f"{target}^{{tree}}").strip()
    except GitError:
        return False
    return bool(merged) and merged[0] == current


def _apply(repo: Path, git: GitRunner, name: str, action: BranchAction,
           pr: Optional[PullRequest], default: str) -> BranchResult:
    try:
        if action is BranchAction.SWITCH_AND_DELETE:
            git.run(repo, "switch", "--quiet", default)
        if action in (BranchAction.DELETE, BranchAction.SWITCH_AND_DELETE):
            # -D (force) is needed for squash merges, where git can't see the
            # merge itself. It is only reached after decide_branch proved it.
            git.run(repo, "branch", "-D", name)
    except GitError as exc:
        return BranchResult(name, BranchAction.FAILED, pr, default, str(exc))
    return BranchResult(name, action, pr, default)
