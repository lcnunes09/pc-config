"""Tests for the overview text that `start` prints."""
import unittest
from pathlib import Path

from pc_cli.branches import BranchAction, BranchResult
from pc_cli.github import PullRequest
from pc_cli.render_repos import render_repos
from pc_cli.repos import Outcome, RepoReport, RepoStatus

ROOT = Path("/home/me/dev")


def report(name, outcome, pulled=0, error="", branches=(), **fields) -> RepoReport:
    status = dict(branch="main", upstream="origin/main", ahead=0, behind=0,
                  changed=0, untracked=0)
    status.update(fields)
    return RepoReport(ROOT / name, outcome, RepoStatus(**status), pulled, error,
                      list(branches))


def pr(number=12, state="MERGED") -> PullRequest:
    return PullRequest(number, state, f"https://github.com/me/api/pull/{number}",
                       "feat/x", "abc")


def branch(action, number=12, state="MERGED", error="") -> BranchResult:
    return BranchResult("feat/x", action, pr(number, state), "main", error)


class RenderReposTest(unittest.TestCase):
    def render(self, *reports):
        return render_repos(list(reports), ROOT, color=False)

    def test_all_clean(self):
        out = self.render(report("api", Outcome.UP_TO_DATE))
        self.assertIn("api  main  up to date", out)
        self.assertIn("1 checked, 0 pulled, 0 need you", out)
        self.assertIn("All clean", out)

    def test_pulled_repo_does_not_need_attention(self):
        out = self.render(report("api", Outcome.PULLED, pulled=3))
        self.assertIn("pulled 3 new commits", out)
        self.assertIn("1 pulled, 0 need you", out)

    def test_local_changes_are_listed_and_need_attention(self):
        out = self.render(report("web", Outcome.BLOCKED_BY_CHANGES, behind=1,
                                 changed=2, untracked=1))
        self.assertIn("1 new commit not pulled", out)
        self.assertIn("uncommitted: 2 changed, 1 untracked", out)
        self.assertIn("Needs you: web", out)

    def test_changes_on_an_up_to_date_repo_still_need_attention(self):
        out = self.render(report("api", Outcome.UP_TO_DATE, untracked=1))
        self.assertIn("Needs you: api", out)

    def test_failures_show_the_git_error(self):
        out = self.render(report("api", Outcome.FETCH_FAILED,
                                 error="fatal: Could not read from remote repository."))
        self.assertIn("fetch failed: fatal: Could not read", out)

    def test_every_outcome_renders(self):
        for outcome in Outcome:
            if outcome is Outcome.PULL:
                continue        # a decision, never a final report
            with self.subTest(outcome=outcome):
                self.assertIn("api", self.render(report("api", outcome)))

    def test_nested_repo_shown_relative_to_root(self):
        self.assertIn("work/web", self.render(report("work/web", Outcome.UP_TO_DATE)))

    def test_no_repos(self):
        self.assertIn("No git repos found", self.render())

    def test_colour_codes_only_when_asked(self):
        coloured = render_repos([report("api", Outcome.UP_TO_DATE)], ROOT, color=True)
        self.assertIn("\033[", coloured)
        self.assertNotIn("\033[", self.render(report("api", Outcome.UP_TO_DATE)))


class RenderBranchesTest(unittest.TestCase):
    def render(self, *results, gh_available=True):
        return render_repos([report("api", Outcome.UP_TO_DATE, branches=results)],
                            ROOT, color=False, gh_available=gh_available)

    def test_deleted_branch_is_listed_and_summarised(self):
        out = self.render(branch(BranchAction.DELETE))
        self.assertIn("deleted feat/x (PR #12 merged)", out)
        self.assertIn("Deleted branches: api: feat/x", out)
        self.assertIn("All clean", out)          # tidying alone needs nothing

    def test_switch_and_delete_says_where_i_am_now(self):
        out = self.render(branch(BranchAction.SWITCH_AND_DELETE))
        self.assertIn("switched to main and deleted feat/x (PR #12 merged)", out)

    def test_merged_without_pr_info_names_main(self):
        out = self.render(BranchResult("feat/x", BranchAction.DELETE, None, "main"))
        self.assertIn("deleted feat/x (merged into main)", out)

    def test_open_pr_is_flagged_with_its_link(self):
        out = self.render(branch(BranchAction.OPEN_PR, 14, "OPEN"))
        self.assertIn("feat/x: PR #14 is open, review and merge it", out)
        self.assertIn("PRs to review and merge:", out)
        self.assertIn("api  https://github.com/me/api/pull/14", out)
        self.assertIn("Needs you: api", out)

    def test_flags_explain_why_nothing_was_deleted(self):
        for action, words in [
                (BranchAction.MERGED_HAS_CHANGES, "uncommitted changes"),
                (BranchAction.MERGED_EXTRA_COMMITS, "commits that aren't in PR #12"),
                (BranchAction.WOULD_DELETE, "would delete feat/x"),
                (BranchAction.FAILED, "couldn't tidy feat/x: boom")]:
            with self.subTest(action=action):
                out = self.render(branch(action, error="boom"))
                self.assertIn(words, out)

    def test_would_delete_does_not_need_attention(self):
        self.assertIn("All clean", self.render(branch(BranchAction.WOULD_DELETE)))

    def test_hint_when_gh_is_missing(self):
        self.assertIn("Install the GitHub CLI", self.render(gh_available=False))
        self.assertNotIn("GitHub CLI", self.render())
