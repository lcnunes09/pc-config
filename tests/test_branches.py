"""Tests for branches.py: deleting merged branches without ever losing work."""
import unittest

from gitfixtures import (GitRepoTestCase, commit, git, merge_on_remote,
                         squash_merge_on_remote, start_branch)
from pc_cli.branches import (BranchAction, BranchFacts, LocalBranch,
                             decide_branch, parse_branches)
from pc_cli.git import GitRunner
from pc_cli.github import PullRequest
from pc_cli.repos import Outcome, sync_repo


class ParseBranchesTest(unittest.TestCase):
    def test_reads_name_tip_upstream_and_gone(self):
        branches = parse_branches(
            "main\tc1\torigin/main\t\n"
            "feat/x\tc2\torigin/feat/x\t[gone]\n"
            "local\tc3\t\t\n")
        self.assertEqual(branches, [
            LocalBranch("main", "c1", "origin/main", upstream_gone=False),
            LocalBranch("feat/x", "c2", "origin/feat/x", upstream_gone=True),
            LocalBranch("local", "c3", None, upstream_gone=False),
        ])


def pr(state="MERGED", number=12) -> PullRequest:
    return PullRequest(number, state, f"https://github.com/me/api/pull/{number}",
                       "feat/x", "c2")


def facts(**fields) -> BranchFacts:
    base = dict(branch=LocalBranch("feat/x", "c2", "origin/feat/x", False),
                is_current=False, is_default=False, pr=None, tip_in_pr=False,
                in_default=False, content_in_default=False)
    base.update(fields)
    return BranchFacts(**base)


class DecideBranchTest(unittest.TestCase):
    """decide_branch holds every rule, as one pure function."""

    def decide(self, changes=False, pull=True, **fields):
        return decide_branch(facts(**fields), current_has_changes=changes, pull=pull)

    def test_squash_merged_pr_deletes_the_branch(self):
        self.assertEqual(self.decide(pr=pr(), tip_in_pr=True), BranchAction.DELETE)

    def test_merged_pr_but_extra_local_commits_is_flagged(self):
        self.assertEqual(self.decide(pr=pr(), tip_in_pr=False),
                         BranchAction.MERGED_EXTRA_COMMITS)

    def test_merged_pr_with_later_commits_already_on_main_deletes(self):
        # The extra commits went in through another PR (often squash-merged),
        # so merging the branch now would change nothing on main.
        self.assertEqual(self.decide(pr=pr(), tip_in_pr=False, content_in_default=True),
                         BranchAction.DELETE)

    def test_content_on_main_without_a_merged_pr_is_kept(self):
        # Content alone is not enough without gh: keep today's safer rule.
        self.assertEqual(self.decide(content_in_default=True), BranchAction.KEEP)
        self.assertEqual(self.decide(pr=pr("CLOSED"), content_in_default=True),
                         BranchAction.KEEP)

    def test_without_gh_merged_and_gone_upstream_deletes(self):
        gone = LocalBranch("feat/x", "c2", "origin/feat/x", True)
        self.assertEqual(self.decide(branch=gone, in_default=True), BranchAction.DELETE)

    def test_new_branch_with_no_commits_is_kept(self):
        # It is "in main" too, but it was never pushed: it's new, not merged.
        fresh = LocalBranch("feat/new", "c1", None, False)
        self.assertEqual(self.decide(branch=fresh, in_default=True), BranchAction.KEEP)

    def test_default_branch_is_never_touched(self):
        self.assertEqual(self.decide(is_default=True, pr=pr(), tip_in_pr=True),
                         BranchAction.KEEP)

    def test_current_merged_branch_switches_then_deletes(self):
        self.assertEqual(self.decide(is_current=True, pr=pr(), tip_in_pr=True),
                         BranchAction.SWITCH_AND_DELETE)

    def test_current_merged_branch_with_changes_is_flagged(self):
        self.assertEqual(self.decide(is_current=True, pr=pr(), tip_in_pr=True,
                                     changes=True), BranchAction.MERGED_HAS_CHANGES)

    def test_current_branch_with_open_pr_is_flagged(self):
        self.assertEqual(self.decide(is_current=True, pr=pr("OPEN")),
                         BranchAction.OPEN_PR)

    def test_other_branch_with_open_pr_is_kept_quietly(self):
        self.assertEqual(self.decide(pr=pr("OPEN")), BranchAction.KEEP)

    def test_closed_unmerged_pr_is_kept(self):
        self.assertEqual(self.decide(pr=pr("CLOSED"), tip_in_pr=True), BranchAction.KEEP)

    def test_no_pull_only_says_what_it_would_delete(self):
        self.assertEqual(self.decide(pr=pr(), tip_in_pr=True, pull=False),
                         BranchAction.WOULD_DELETE)
        self.assertEqual(self.decide(is_current=True, pr=pr(), tip_in_pr=True,
                                     pull=False), BranchAction.WOULD_DELETE)


class FakePullRequests:
    """Stands in for gh: returns PRs we set up, keyed by branch name."""

    def __init__(self, prs=None):
        self.prs = prs

    def for_repo(self, repo):
        return self.prs


class CleanupTest(GitRepoTestCase):
    """End to end on real repos, the way GitHub merges them."""

    def setUp(self):
        super().setUp()
        self.git = GitRunner(timeout=30)
        self.repo = self.clone("api")

    def branches(self):
        return git(self.repo, "branch", "--format=%(refname:short)").splitlines()

    def merged_pr(self, branch, state="MERGED", number=12):
        tip = git(self.repo, "rev-parse", branch)
        return {branch: PullRequest(number, state, f"https://x/pull/{number}", branch, tip)}

    def test_squash_merged_branch_im_on_is_deleted_and_main_is_pulled(self):
        start_branch(self.repo, "feat/x")
        prs = self.merged_pr("feat/x")
        squash_merge_on_remote(self.tmp, "feat/x")
        report = sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(prs))
        self.assertEqual(self.branches(), ["main"])
        self.assertEqual(report.status.branch, "main")
        self.assertEqual(report.outcome, Outcome.PULLED)
        self.assertEqual([(b.name, b.action) for b in report.branches],
                         [("feat/x", BranchAction.SWITCH_AND_DELETE)])

    def test_squash_merged_branch_im_not_on_is_deleted(self):
        start_branch(self.repo, "feat/x")
        prs = self.merged_pr("feat/x")
        git(self.repo, "switch", "-q", "main")
        squash_merge_on_remote(self.tmp, "feat/x")
        report = sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(prs))
        self.assertEqual(self.branches(), ["main"])
        self.assertEqual(report.branches[0].action, BranchAction.DELETE)

    def test_without_gh_a_normally_merged_branch_is_still_deleted(self):
        start_branch(self.repo, "feat/x")
        git(self.repo, "switch", "-q", "main")
        merge_on_remote(self.tmp, "feat/x")
        sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(None))
        self.assertEqual(self.branches(), ["main"])

    def test_without_gh_a_squash_merged_branch_is_kept(self):
        # No PR info and no shared commits: we can't prove it, so we don't delete.
        start_branch(self.repo, "feat/x")
        git(self.repo, "switch", "-q", "main")
        squash_merge_on_remote(self.tmp, "feat/x")
        sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(None))
        self.assertIn("feat/x", self.branches())

    def test_uncommitted_changes_keep_me_on_the_merged_branch(self):
        start_branch(self.repo, "feat/x")
        prs = self.merged_pr("feat/x")
        squash_merge_on_remote(self.tmp, "feat/x")
        (self.repo / "README.md").write_text("still editing")
        report = sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(prs))
        self.assertIn("feat/x", self.branches())
        self.assertEqual(report.status.branch, "feat/x")
        self.assertEqual((self.repo / "README.md").read_text(), "still editing")
        self.assertEqual(report.branches[0].action, BranchAction.MERGED_HAS_CHANGES)

    def test_commits_added_after_the_merge_keep_the_branch(self):
        start_branch(self.repo, "feat/x")
        prs = self.merged_pr("feat/x")
        squash_merge_on_remote(self.tmp, "feat/x")
        commit(self.repo, "after-merge.txt")             # not in the PR
        report = sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(prs))
        self.assertIn("feat/x", self.branches())
        self.assertEqual(report.branches[0].action, BranchAction.MERGED_EXTRA_COMMITS)

    def test_later_commits_merged_by_another_pr_dont_keep_the_branch(self):
        # PR 1 squash-merges the branch; a later commit on the same branch is
        # then merged through PR 2 from another branch. Nothing is left to keep.
        start_branch(self.repo, "feat/x")
        prs = self.merged_pr("feat/x")
        squash_merge_on_remote(self.tmp, "feat/x")
        commit(self.repo, "after-merge.txt", "later")
        git(self.repo, "push", "-q", "origin", "HEAD:feat/y")
        squash_merge_on_remote(self.tmp, "feat/y")
        report = sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(prs))
        self.assertEqual(self.branches(), ["main"])
        self.assertEqual(report.branches[0].action, BranchAction.SWITCH_AND_DELETE)

    def test_later_commit_that_differs_from_main_keeps_the_branch(self):
        start_branch(self.repo, "feat/x")
        prs = self.merged_pr("feat/x")
        squash_merge_on_remote(self.tmp, "feat/x")
        commit(self.repo, "after-merge.txt", "mine")
        git(self.repo, "push", "-q", "origin", "HEAD:feat/y")
        squash_merge_on_remote(self.tmp, "feat/y")
        commit(self.repo, "after-merge.txt", "edited again")   # not on main
        report = sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(prs))
        self.assertIn("feat/x", self.branches())
        self.assertEqual(report.branches[0].action, BranchAction.MERGED_EXTRA_COMMITS)

    def test_open_pr_on_current_branch_is_flagged_with_its_link(self):
        start_branch(self.repo, "feat/x")
        prs = self.merged_pr("feat/x", state="OPEN", number=14)
        report = sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests(prs))
        self.assertIn("feat/x", self.branches())
        self.assertEqual(report.branches[0].action, BranchAction.OPEN_PR)
        self.assertEqual(report.branches[0].pr.url, "https://x/pull/14")

    def test_no_pull_deletes_nothing(self):
        start_branch(self.repo, "feat/x")
        prs = self.merged_pr("feat/x")
        squash_merge_on_remote(self.tmp, "feat/x")
        report = sync_repo(self.repo, self.git, pull=False, prs=FakePullRequests(prs))
        self.assertIn("feat/x", self.branches())
        self.assertEqual(report.status.branch, "feat/x")
        self.assertEqual(report.branches[0].action, BranchAction.WOULD_DELETE)

    def test_fresh_local_branch_is_kept(self):
        git(self.repo, "switch", "-q", "-c", "feat/new")
        report = sync_repo(self.repo, self.git, pull=True, prs=FakePullRequests({}))
        self.assertIn("feat/new", self.branches())
        self.assertEqual(report.branches, [])


if __name__ == "__main__":
    unittest.main()
