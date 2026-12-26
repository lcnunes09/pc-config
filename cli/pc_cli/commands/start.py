"""`pc start`: fetch your repos, pull what's safe, flag the rest.

repos.py and branches.py hold the rules, render_repos.py the output.
"""
import argparse
import os
import sys
from pathlib import Path
from typing import Dict

from pc_cli.console import add_no_color, fail, use_color, warn
from pc_cli.git import GitRunner
from pc_cli.github import GhPullRequests
from pc_cli.help import add_command
from pc_cli.render_repos import render_repos
from pc_cli.repos import DEFAULT_DEPTH, find_repos, sync_all


def default_dev_root() -> Path:
    # Where your repos live. Override with PC_DEV_ROOT or --root.
    return Path(os.environ.get("PC_DEV_ROOT", Path.home() / "dev"))


def register(commands) -> None:
    parser = add_command(commands, "start",
                         "overview of your local repos: pulls new commits and deletes "
                         "merged branches when safe, flags open PRs",
                         examples=["start", "start --no-pull", "start --root ~/code"])
    parser.add_argument("--root", type=Path, default=default_dev_root(),
                        help="folder with your repos (default: ~/dev, or $PC_DEV_ROOT)")
    parser.add_argument("--depth", type=int, default=DEFAULT_DEPTH,
                        help=f"how many folder levels to look for repos "
                             f"(default: {DEFAULT_DEPTH})")
    parser.add_argument("--no-pull", action="store_true",
                        help="fetch and report only; no pulls, no branch deletions")
    add_no_color(parser)
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    root = args.root.expanduser()
    if not os.path.isdir(root):     # unlike Path.is_dir(), never raises
        return fail(f"{root} is not a folder. Use --root or set PC_DEV_ROOT.")
    unreadable: Dict[Path, OSError] = {}
    repos = find_repos(root, args.depth, unreadable.__setitem__)
    if root in unreadable:
        return fail(f"can't read {root} ({unreadable[root].strerror})")
    for folder, error in unreadable.items():
        warn(f"skipped {folder} ({error.strerror})")

    if repos:
        print(f"Fetching {len(repos)} repos...", file=sys.stderr)
    prs = GhPullRequests()
    reports = sync_all(repos, GitRunner(), pull=not args.no_pull, prs=prs)
    sys.stdout.write(render_repos(reports, root, color=use_color(args),
                                  gh_available=prs.available()))
    return 0
