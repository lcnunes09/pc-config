"""Tests for github.py: reading pull requests through the gh command."""
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from pc_cli.github import GhPullRequests, PullRequest, parse_pull_requests


def pr_json(**fields) -> dict:
    base = {"number": 12, "state": "MERGED", "url": "https://github.com/me/api/pull/12",
            "headRefName": "feat/x", "headRefOid": "abc123", "isCrossRepository": False}
    base.update(fields)
    return base


class ParsePullRequestsTest(unittest.TestCase):
    def test_maps_branch_name_to_its_pull_request(self):
        prs = parse_pull_requests(json.dumps([pr_json()]))
        self.assertEqual(prs, {"feat/x": PullRequest(
            12, "MERGED", "https://github.com/me/api/pull/12", "feat/x", "abc123")})

    def test_newest_pull_request_wins_when_a_branch_name_was_reused(self):
        # gh lists newest first
        prs = parse_pull_requests(json.dumps([
            pr_json(number=20, state="OPEN"), pr_json(number=12, state="MERGED")]))
        self.assertEqual(prs["feat/x"].number, 20)

    def test_ignores_pull_requests_from_forks(self):
        # Someone else's fork can have a branch with the same name as mine.
        prs = parse_pull_requests(json.dumps([pr_json(isCrossRepository=True)]))
        self.assertEqual(prs, {})


class GhPullRequestsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def fake_gh(self, script: str) -> str:
        """A stand-in `gh` program, so tests never call GitHub."""
        path = self.tmp / "gh"
        path.write_text("#!/bin/sh\n" + script + "\n")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
        return str(path)

    def test_returns_pull_requests_by_branch(self):
        payload = json.dumps([pr_json()])
        gh = GhPullRequests(executable=self.fake_gh(f"cat <<'END'\n{payload}\nEND"))
        self.assertEqual(gh.for_repo(self.tmp)["feat/x"].number, 12)

    def test_runs_in_the_repo_folder_with_fixed_arguments(self):
        log = self.tmp / "args.txt"
        gh = GhPullRequests(executable=self.fake_gh(
            f'pwd > "{log}"; printf "%s\\n" "$@" >> "{log}"; echo "[]"'))
        gh.for_repo(self.tmp)
        lines = log.read_text().splitlines()
        self.assertEqual(os.path.realpath(lines[0]), os.path.realpath(self.tmp))
        self.assertEqual(lines[1:4], ["pr", "list", "--state"])

    def test_gh_error_means_unknown_not_a_crash(self):
        gh = GhPullRequests(executable=self.fake_gh("echo 'not logged in' >&2; exit 4"))
        self.assertIsNone(gh.for_repo(self.tmp))

    def test_gh_not_installed_means_unknown(self):
        gh = GhPullRequests(executable=str(self.tmp / "no-such-gh"))
        self.assertIsNone(gh.for_repo(self.tmp))
        self.assertFalse(gh.available())

    def test_bad_json_means_unknown(self):
        gh = GhPullRequests(executable=self.fake_gh("echo 'oops'"))
        self.assertIsNone(gh.for_repo(self.tmp))
