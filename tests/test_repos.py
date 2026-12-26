"""Tests for repos.py: finding repos, reading their state, and safe pulling."""
import os
import unittest
from pathlib import Path
from unittest import mock

from gitfixtures import GitRepoTestCase, commit, git, make_unreadable
from pc_cli.git import GitRunner
from pc_cli.repos import (Outcome, RepoStatus, decide, find_repos,
                          parse_status, sync_repo)


class ParseStatusTest(unittest.TestCase):
    """parse_status is pure: porcelain text in, RepoStatus out."""

    def test_clean_branch_tracking_upstream(self):
        status = parse_status(
            "# branch.oid abc\n# branch.head main\n"
            "# branch.upstream origin/main\n# branch.ab +1 -2\n")
        self.assertEqual(status, RepoStatus(branch="main", upstream="origin/main",
                                            ahead=1, behind=2, changed=0, untracked=0))

    def test_counts_changed_and_untracked_files(self):
        status = parse_status(
            "# branch.head main\n"
            "1 .M N... 100644 100644 100644 a b file.py\n"
            "2 R. N... 100644 100644 100644 a b R100 new.py\told.py\n"
            "u UU N... 100644 100644 100644 100644 a b c both.py\n"
            "? notes.txt\n? tmp/\n")
        self.assertEqual((status.changed, status.untracked), (3, 2))

    def test_detached_head_has_no_branch(self):
        status = parse_status("# branch.oid abc\n# branch.head (detached)\n")
        self.assertIsNone(status.branch)

    def test_no_upstream(self):
        status = parse_status("# branch.head feature\n")
        self.assertIsNone(status.upstream)
        self.assertIsNone(status.behind)

    def test_upstream_deleted_on_remote_has_no_counts(self):
        status = parse_status("# branch.head old\n# branch.upstream origin/old\n")
        self.assertEqual(status.upstream, "origin/old")
        self.assertIsNone(status.ahead)


def status(**fields) -> RepoStatus:
    base = dict(branch="main", upstream="origin/main", ahead=0, behind=0,
                changed=0, untracked=0)
    base.update(fields)
    return RepoStatus(**base)


class DecideTest(unittest.TestCase):
    """decide is the whole 'is it safe to pull?' policy, as one pure function."""

    def test_up_to_date(self):
        self.assertEqual(decide(status(), pull=True), Outcome.UP_TO_DATE)

    def test_behind_and_clean_pulls(self):
        self.assertEqual(decide(status(behind=2), pull=True), Outcome.PULL)

    def test_untracked_files_do_not_block_a_pull(self):
        # git refuses a fast-forward that would overwrite an untracked file,
        # so pulling next to untracked files can't lose anything.
        self.assertEqual(decide(status(behind=2, untracked=1), pull=True), Outcome.PULL)

    def test_uncommitted_changes_block_a_pull(self):
        self.assertEqual(decide(status(behind=2, changed=1), pull=True),
                         Outcome.BLOCKED_BY_CHANGES)

    def test_no_pull_flag_only_reports(self):
        self.assertEqual(decide(status(behind=2), pull=False), Outcome.BEHIND)

    def test_diverged(self):
        self.assertEqual(decide(status(ahead=1, behind=1), pull=True), Outcome.DIVERGED)

    def test_ahead_means_unpushed_commits(self):
        self.assertEqual(decide(status(ahead=3), pull=True), Outcome.AHEAD)

    def test_detached(self):
        self.assertEqual(decide(status(branch=None, upstream=None, ahead=None,
                                       behind=None), pull=True), Outcome.DETACHED)

    def test_no_upstream(self):
        self.assertEqual(decide(status(upstream=None, ahead=None, behind=None),
                                pull=True), Outcome.NO_UPSTREAM)

    def test_upstream_gone(self):
        self.assertEqual(decide(status(ahead=None, behind=None), pull=True),
                         Outcome.UPSTREAM_GONE)


class FindReposTest(GitRepoTestCase):
    def test_finds_repos_one_and_two_levels_down_and_skips_the_rest(self):
        self.clone("api")
        (self.dev / "work").mkdir()
        self.clone("web", parent=self.dev / "work")
        (self.dev / "notes").mkdir()                      # plain folder: skipped
        (self.dev / ".cache").mkdir()                     # hidden: skipped
        self.clone("hidden", parent=self.dev / ".cache")
        found = [p.relative_to(self.dev) for p in find_repos(self.dev)]
        self.assertEqual(found, [Path("api"), Path("work/web")])

    def test_does_not_look_inside_a_repo(self):
        api = self.clone("api")
        self.clone("vendored", parent=api)
        self.assertEqual(find_repos(self.dev), [api])

    def test_missing_root_gives_empty_list(self):
        self.assertEqual(find_repos(self.dev / "nope"), [])

    def test_unreadable_folder_is_reported_and_the_rest_still_found(self):
        api, web = self.clone("api"), self.clone("web")
        locked = self.dev / "locked"
        locked.mkdir()
        make_unreadable(self, locked)
        for depth in (1, 2):
            with self.subTest(depth=depth):
                problems = {}
                found = find_repos(self.dev, depth, problems.__setitem__)
                self.assertEqual(found, [api, web])
                self.assertEqual(list(problems), [locked])

    def test_folder_that_cannot_be_listed_is_reported_and_skipped(self):
        """Same rule without real permissions, so it also runs as root."""
        api = self.clone("api")
        locked = self.dev / "locked"
        locked.mkdir()
        real_scandir = os.scandir

        def scandir(folder):
            if Path(folder) == locked:
                raise PermissionError(13, "Permission denied", str(folder))
            return real_scandir(folder)

        problems = {}
        with mock.patch("pc_cli.repos.os.scandir", scandir):
            found = find_repos(self.dev, on_error=problems.__setitem__)
        self.assertEqual(found, [api])
        self.assertEqual(list(problems), [locked])


class SyncRepoTest(GitRepoTestCase):
    """End to end against real repos: fetch, decide, maybe fast-forward."""

    def setUp(self):
        super().setUp()
        self.git = GitRunner(timeout=30)

    def test_pulls_when_behind_and_clean(self):
        repo = self.clone("api")
        self.push_new_commit()
        report = sync_repo(repo, self.git, pull=True)
        self.assertEqual(report.outcome, Outcome.PULLED)
        self.assertEqual(report.pulled, 1)
        self.assertTrue((repo / "new.txt").exists())
        self.assertEqual(report.status.behind, 0)

    def test_no_pull_leaves_the_repo_alone(self):
        repo = self.clone("api")
        self.push_new_commit()
        report = sync_repo(repo, self.git, pull=False)
        self.assertEqual(report.outcome, Outcome.BEHIND)
        self.assertEqual(report.status.behind, 1)
        self.assertFalse((repo / "new.txt").exists())

    def test_local_changes_block_the_pull_and_are_kept(self):
        repo = self.clone("api")
        (repo / "README.md").write_text("my edit")
        (repo / "scratch.txt").write_text("draft")
        self.push_new_commit()
        report = sync_repo(repo, self.git, pull=True)
        self.assertEqual(report.outcome, Outcome.BLOCKED_BY_CHANGES)
        self.assertEqual((report.status.changed, report.status.untracked), (1, 1))
        self.assertEqual((repo / "README.md").read_text(), "my edit")
        self.assertFalse((repo / "new.txt").exists())

    def test_untracked_file_in_the_way_stops_the_pull_without_losing_it(self):
        repo = self.clone("api")
        (repo / "new.txt").write_text("my own draft")   # same name as incoming
        self.push_new_commit("new.txt")
        report = sync_repo(repo, self.git, pull=True)
        self.assertEqual(report.outcome, Outcome.PULL_FAILED)
        self.assertEqual((repo / "new.txt").read_text(), "my own draft")

    def test_diverged_is_flagged_not_merged(self):
        repo = self.clone("api")
        commit(repo, "mine.txt")
        self.push_new_commit()
        before = git(repo, "rev-parse", "HEAD")
        report = sync_repo(repo, self.git, pull=True)
        self.assertEqual(report.outcome, Outcome.DIVERGED)
        self.assertEqual(git(repo, "rev-parse", "HEAD"), before)

    def test_branch_without_upstream(self):
        repo = self.clone("api")
        git(repo, "switch", "-q", "-c", "local-only")
        report = sync_repo(repo, self.git, pull=True)
        self.assertEqual(report.outcome, Outcome.NO_UPSTREAM)
        self.assertEqual(report.status.branch, "local-only")

    def test_detached_head(self):
        repo = self.clone("api")
        git(repo, "switch", "-q", "--detach")
        self.assertEqual(sync_repo(repo, self.git, pull=True).outcome, Outcome.DETACHED)

    def test_fetch_failure_is_reported_and_local_state_still_shown(self):
        repo = self.clone("api")
        git(repo, "remote", "set-url", "origin", str(self.tmp / "gone.git"))
        (repo / "scratch.txt").write_text("draft")
        report = sync_repo(repo, self.git, pull=True)
        self.assertEqual(report.outcome, Outcome.FETCH_FAILED)
        self.assertTrue(report.error)
        self.assertEqual(report.status.untracked, 1)

    def test_repo_without_remote_is_not_a_fetch_failure(self):
        repo = self.dev / "local"
        git(self.tmp, "init", "-q", "-b", "main", str(repo))
        commit(repo, "a.txt")
        self.assertEqual(sync_repo(repo, self.git, pull=True).outcome, Outcome.NO_UPSTREAM)


if __name__ == "__main__":
    unittest.main()
