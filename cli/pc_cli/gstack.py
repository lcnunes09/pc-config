"""Installs or updates gstack (github.com/garrytan/gstack) for Claude Code.

This follows gstack's own README for Claude Code:

    git clone --single-branch --depth 1 https://github.com/garrytan/gstack.git \\
        ~/.claude/skills/gstack && cd ~/.claude/skills/gstack && ./setup

with these setup flags:
  --yes          lets setup install its pinned, checksum-verified Bun if Bun
                 is missing or too old (gstack needs Bun; Git must already exist)
  --no-prefix    short names (/qa, not /gstack-qa), matching claude/skills.json
  --include ...  the gstack skills listed in claude/skills.json, so the
                 install follows the same list as everything else (gstack's
                 default "core" pack doesn't have design-consultation or
                 design-review)

Running it again updates: `git pull --ff-only`, then setup again. That makes
the command idempotent: safe to run any number of times.

This module only *plans* the commands (pure functions, easy to test).
commands/gstack.py runs them.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from pc_cli.catalog import Catalog

GSTACK_REPO = "https://github.com/garrytan/gstack.git"
# Local fix: design-review's detector scan must read the persisted
# dom/<RUN_ID>/ folder, never the temp dump (it refuses temp paths). See
# claude/gstack-detector-scan.patch. The patched files are reset before each
# update so `git pull` never trips on them, then the patch is re-applied.
PATCH_FILE = Path(__file__).resolve().parents[2] / "claude" / "gstack-detector-scan.patch"
PATCHED_FILES = ["scripts/resolvers/design.ts", "design-review/SKILL.md",
                 "docs/context-bill.md"]
PREFIX = "gstack-"
# The only gstack skill whose folder name itself starts with "gstack-".
KEEPS_PREFIX = {"gstack-upgrade"}


@dataclass(frozen=True)
class Prerequisite:
    """A tool gstack's setup needs. Any one name in `commands` is enough."""
    name: str
    commands: Tuple[str, ...]
    apt_package: str

    def fix(self) -> str:
        return f"sudo apt-get install -y {self.apt_package}"


# From gstack's ./setup: git to fetch it, and, only when Bun is missing,
# curl + sha256sum (or shasum) + unzip to download and verify Bun.
# It checks these mid-setup; checking first gives one clear message instead.
ALWAYS_NEEDED = (Prerequisite("git", ("git",), "git"),)
NEEDED_TO_FETCH_BUN = (
    Prerequisite("curl", ("curl",), "curl"),
    Prerequisite("sha256sum", ("sha256sum", "shasum"), "coreutils"),
    Prerequisite("unzip", ("unzip",), "unzip"),
)


def missing_prerequisites(which: Callable[[str], Optional[str]]) -> List[Prerequisite]:
    """Tools that aren't on PATH. `which` is shutil.which, injected for tests."""
    needed = list(ALWAYS_NEEDED)
    if not which("bun"):
        needed += NEEDED_TO_FETCH_BUN
    return [p for p in needed if not any(which(cmd) for cmd in p.commands)]


@dataclass(frozen=True)
class Step:
    description: str
    command: List[str]
    cwd: Optional[Path] = None  # None = current folder
    optional: bool = False      # a failure is reported, but the install goes on

    def display(self) -> str:
        where = f"(in {self.cwd}) " if self.cwd else ""
        return where + " ".join(self.command)


def gstack_includes(catalog: Catalog) -> List[str]:
    """Folder names of the gstack skills to install, from the catalog."""
    return [_folder_name(s.skill) for s in catalog.skills
            if s.source == "gstack" and s.enabled]


def _folder_name(skill_name: str) -> str:
    # A few gstack skills are *named* gstack-<x> (e.g. gstack-ship) while their
    # folder is <x>. setup's --include wants the folder name.
    if skill_name.startswith(PREFIX) and skill_name not in KEEPS_PREFIX:
        return skill_name[len(PREFIX):]
    return skill_name


def is_installed(gstack_dir: Path) -> bool:
    return (gstack_dir / ".git").exists()


def install_steps(gstack_dir: Path, includes: List[str]) -> List[Step]:
    steps: List[Step] = []
    if is_installed(gstack_dir):
        steps.append(Step("Reset local gstack patch",
                          ["git", "-C", str(gstack_dir), "checkout", "--", *PATCHED_FILES],
                          optional=True))
        steps.append(Step("Update gstack",
                          ["git", "-C", str(gstack_dir), "pull", "--ff-only"]))
    else:
        steps.append(Step("Download gstack",
                          ["git", "clone", "--single-branch", "--depth", "1",
                           GSTACK_REPO, str(gstack_dir)]))
    steps.append(Step("Run gstack setup",
                      ["./setup", "--yes", "--no-prefix", "--include", ",".join(includes)],
                      cwd=gstack_dir))
    steps.append(Step("Apply detector-scan patch (skipped if upstream fixed it)",
                      ["git", "-C", str(gstack_dir), "apply", str(PATCH_FILE)],
                      optional=True))
    steps.append(Step("Regenerate skill docs",
                      ["bun", "run", "gen:skill-docs"], cwd=gstack_dir, optional=True))
    return steps
