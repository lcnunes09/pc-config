"""Pull request info from GitHub, through the official `gh` command.

Why we need it: GitHub's "Squash and merge" puts a *new* commit on main, so the
branch's own commits never land there and `git branch --merged` can't tell the
branch was merged. GitHub itself knows, so we ask it.

gh is optional. If it isn't installed, isn't logged in, or the repo isn't on
GitHub, for_repo() returns None ("don't know") and the caller falls back to
plain git. It never raises, so a GitHub problem can't break `start`.
"""
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Protocol

from pc_cli.git import CommandError, CommandRunner

PR_FIELDS = "number,state,url,headRefName,headRefOid,isCrossRepository"
PR_LIMIT = "100"   # newest PRs are enough to cover branches still on disk


@dataclass(frozen=True)
class PullRequest:
    number: int
    state: str        # OPEN, MERGED or CLOSED
    url: str
    branch: str
    head_sha: str     # the last commit GitHub saw on the branch

    @property
    def merged(self) -> bool:
        return self.state == "MERGED"

    @property
    def open(self) -> bool:
        return self.state == "OPEN"


class PullRequestSource(Protocol):
    """Anything that can say which PR belongs to which branch. The real one is
    GhPullRequests; tests pass a fake, so they never talk to GitHub."""

    def for_repo(self, repo: Path) -> Optional[Dict[str, PullRequest]]: ...


class NoPullRequests:
    """Used when PR info is unavailable: always "don't know"."""

    def for_repo(self, repo: Path) -> Optional[Dict[str, PullRequest]]:
        return None


class GhError(CommandError):
    pass


class GhRunner(CommandRunner):
    error = GhError
    env_overrides = {"GH_PROMPT_DISABLED": "1", "NO_COLOR": "1",
                     "GH_NO_UPDATE_NOTIFIER": "1"}

    def run(self, repo: Path, *args: str) -> str:
        # gh works out the GitHub repo from the folder's git remotes.
        return self._run(list(args), cwd=repo)


class GhPullRequests:
    def __init__(self, executable: str = "gh", timeout: float = 30.0):
        self.gh = GhRunner(executable, timeout)

    def available(self) -> bool:
        return shutil.which(self.gh.executable) is not None

    def for_repo(self, repo: Path) -> Optional[Dict[str, PullRequest]]:
        try:
            output = self.gh.run(repo, "pr", "list", "--state", "all",
                                 "--limit", PR_LIMIT, "--json", PR_FIELDS)
            return parse_pull_requests(output)
        except (GhError, ValueError, KeyError, TypeError):
            return None


def parse_pull_requests(text: str) -> Dict[str, PullRequest]:
    """gh's JSON -> {branch name: newest PR from that branch}. Pure function.
    PRs from forks are skipped: their branch names are someone else's."""
    by_branch: Dict[str, PullRequest] = {}
    for item in json.loads(text):
        if item.get("isCrossRepository"):
            continue
        branch = item["headRefName"]
        if branch in by_branch:      # gh lists newest first; keep the newest
            continue
        by_branch[branch] = PullRequest(int(item["number"]), item["state"], item["url"],
                                        branch, item["headRefOid"])
    return by_branch
