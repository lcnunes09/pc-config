"""Tests for the overview text that `start` prints."""
import unittest
from pathlib import Path

from pc_cli.render_repos import render_repos
from pc_cli.repos import Outcome, RepoReport, RepoStatus

ROOT = Path("/home/me/dev")


def report(name, outcome, pulled=0, error="", **fields) -> RepoReport:
    status = dict(branch="main", upstream="origin/main", ahead=0, behind=0,
                  changed=0, untracked=0)
    status.update(fields)
    return RepoReport(ROOT / name, outcome, RepoStatus(**status), pulled, error)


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
