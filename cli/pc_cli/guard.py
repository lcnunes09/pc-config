"""Public-repo guard: stop personal data and secrets from being committed.

This repo is public and meant to be forked, so anything committed is published
for good. The guard scans tracked files and their names (or, with --staged,
exactly what is about to be committed). Commit messages are published too, so
--message checks one before it is saved and --commits checks a range of them.
It fails if it finds:

- secrets with a known shape (private keys, GitHub/AWS/Anthropic/Google tokens),
- personal data with a known shape (real email addresses, home folders that
  carry a real user name),
- the owner's own "personal words" (names, machine names...).

The personal words can't live in this repo: the list itself would leak them.
They come from a gitignored `.public-guard.local` file (one word per line) and
from the PUBLIC_GUARD_WORDS environment variable, which CI fills from an
encrypted Actions secret. A finding names the rule and the line, never the
personal word itself, because CI logs of a public repo are public too. For the
same reason a match inside a file name is printed as ***.

A line that must contain a match (documentation of the rule, say) can opt out
with the marker in ALLOW_MARKER.

Run it with `make check-public`, or let the git hooks (`make hooks`) and CI
run it for you.
"""
import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Mapping, Optional, Sequence

ALLOW_MARKER = "public-guard: allow"
WORDS_FILE = ".public-guard.local"
WORDS_ENV = "PUBLIC_GUARD_WORDS"

# Stand-in names that are fine in docs and examples: /home/username, C:\Users\<you>...
# The last part makes sure the name ends there, so "me" does not excuse "me-jane".
_PLACEHOLDER_USERS = (r"(?!(?:username|user|you|your-?name|me|runner|ubuntu|<[^>]*>|\$\w+)"
                      r"(?![\w-]|\.\w))")
_USER_NAME = r"[A-Za-z0-9_][A-Za-z0-9._-]*"
# `git commit --verbose` puts the diff below this line; git drops it from the message.
_SCISSORS = re.compile(r"^# -+ >8 -+$")


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: "re.Pattern[str]"
    message: str


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str
    message: str

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{where}: [{self.rule}] {self.message}"


GENERIC_RULES = (
    Rule("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
         "a private key; keys never belong in a repo"),
    Rule("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})"),
         "a GitHub token; revoke it on GitHub, then remove it"),
    Rule("aws-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
         "an AWS access key; revoke it, then remove it"),
    Rule("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
         "an Anthropic API key; revoke it, then remove it"),
    Rule("google-oauth-secret", re.compile(r"\bGOCSPX-[A-Za-z0-9_-]{20,}"),
         "a Google OAuth client secret; rotate it, then remove it"),
    # Any address except placeholders, no-reply addresses and the addresses bots sign
    # commits with (Dependabot, Cursor): those are made to be public.
    Rule("email", re.compile(
        r"\b(?!(?:support@github|cursoragent@cursor)\.com\b)[A-Za-z0-9._%+-]+"
        r"@(?!(?:[A-Za-z0-9-]+\.)*(?:example\.(?:com|org|net)|"
        r"users\.noreply\.github\.com|noreply\.github\.com)\b)"
        r"(?<!\bgit@)(?<!\bnoreply@)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
         "an email address; use you@example.com in examples"),
    Rule("home-path", re.compile(r"(?<![\w.-])/home/" + _PLACEHOLDER_USERS + _USER_NAME),
         "a home folder with a real user name; use ~ or $HOME"),
    # "C:/Users/..." is left to the Windows rule; /Users/Shared exists on every Mac.
    Rule("mac-home-path", re.compile(
        r"(?<![\w.-])(?<!\b[A-Za-z]:)/Users/(?!Shared\b)" + _PLACEHOLDER_USERS + _USER_NAME),
         "a Mac home folder with a real user name; use ~ or $HOME"),
    # Backslashes may be doubled, as JSON does.
    Rule("windows-user-path", re.compile(
        r"(?:[A-Za-z]:\\{1,2}Users\\{1,2}|\b[A-Za-z]:/Users/|/mnt/[a-z]/Users/)"
        + _PLACEHOLDER_USERS + _USER_NAME,
        re.IGNORECASE),
         "a Windows user folder with a real user name; use <you>"),
)


def load_personal_words(path: Path, env: Mapping[str, str] = os.environ) -> List[str]:
    """Words from the gitignored file, then from the environment variable."""
    words: List[str] = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                words.append(line)
    for item in re.split(r"[,\n]", env.get(WORDS_ENV, "")):
        if item.strip():
            words.append(item.strip())
    return words


def _word_rules(words: Sequence[str], before: str, after: str) -> List[Rule]:
    """One rule per personal word; `before` and `after` say where a word may start and end."""
    return [Rule("personal-word",
                 re.compile(before + re.escape(word) + after, re.IGNORECASE),
                 f"personal word #{number} from your private list")
            for number, word in enumerate(words, start=1)]


def _text_rules(words: Sequence[str]) -> List[Rule]:
    return [*GENERIC_RULES, *_word_rules(words, r"(?<![\w-])", r"(?![\w-])")]


def _path_rules(words: Sequence[str]) -> List[Rule]:
    # File names use - and _ where text uses spaces, so there they separate words.
    return [*GENERIC_RULES, *_word_rules(words, r"(?<![^\W_])", r"(?![^\W_])")]


def scan_text(path: str, text: str, words: Sequence[str] = ()) -> List[Finding]:
    rules = _text_rules(words)
    return [Finding(path, number, rule.name, rule.message)
            for number, line in enumerate(text.splitlines(), start=1)
            if ALLOW_MARKER not in line
            for rule in rules if rule.pattern.search(line)]


def _redact_path(path: str, words: Sequence[str]) -> str:
    for rule in _path_rules(words):
        path = rule.pattern.sub("***", path)
    return path


def scan_path(path: str, words: Sequence[str] = ()) -> List[Finding]:
    """Check a file's name. There is no line to point at, so the finding uses line 0."""
    shown = _redact_path(path, words)
    return [Finding(shown, 0, rule.name, f"the file name holds {rule.message}")
            for rule in _path_rules(words) if rule.pattern.search(path)]


def scan_message(text: str, words: Sequence[str] = ()) -> List[Finding]:
    """Check a commit message git is about to save, minus the parts git will remove.

    Comment lines are blanked, not dropped, so line numbers still match the file.
    """
    kept = []
    for line in text.splitlines():
        if _SCISSORS.match(line):
            break
        kept.append("" if line.startswith("#") else line)
    return scan_text("commit message", "\n".join(kept), words)


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True).stdout


def _files(repo: Path, staged: bool) -> List[str]:
    if staged:
        out = _git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    else:
        out = _git(repo, "ls-files", "-z")
    return [name for name in out.decode("utf-8").split("\0") if name]


def _content(repo: Path, name: str, staged: bool) -> Optional[bytes]:
    if staged:
        return _git(repo, "show", f":{name}")
    file = repo / name
    if file.is_symlink():  # git publishes the target of a link as its content
        return os.fsencode(os.readlink(file))
    return file.read_bytes() if file.is_file() else None


def scan_repo(repo: Path, staged: bool, words: Sequence[str]) -> List[Finding]:
    findings = []
    for name in _files(repo, staged):
        findings.extend(scan_path(name, words))
        data = _content(repo, name, staged)
        if data is None or b"\0" in data:  # deleted, or binary
            continue
        text = data.decode("utf-8", errors="replace")
        findings.extend(scan_text(_redact_path(name, words), text, words))
    return findings


def scan_commits(repo: Path, commits: str, words: Sequence[str]) -> List[Finding]:
    """Check the messages of a range such as origin/main..HEAD.

    Only a range, never the whole history: a message that is already published
    can't be fixed by a new commit, so it would keep the check red for good.
    """
    log = _git(repo, "log", "-z", "--format=%H%n%B", "--end-of-options", commits, "--")
    findings = []
    for entry in log.decode("utf-8", errors="replace").split("\0"):
        sha, _, message = entry.partition("\n")
        findings.extend(scan_text(f"commit {sha[:12]}", message, words))
    return findings


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="public-guard",
        description="Fail if tracked files or commit messages hold secrets or personal data.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true",
                      help="scan what is about to be committed (used by the pre-commit hook)")
    mode.add_argument("--message", type=Path, metavar="FILE",
                      help="scan only this commit message (used by the commit-msg hook)")
    mode.add_argument("--commits", metavar="RANGE",
                      help="also scan the commit messages in a range, like origin/main..HEAD")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repo to scan")
    args = parser.parse_args(list(argv) if argv is not None else None)

    words = load_personal_words(args.repo / WORDS_FILE)
    if args.message:
        text = args.message.read_text(encoding="utf-8", errors="replace")
        findings = scan_message(text, words)
    else:
        findings = scan_repo(args.repo, staged=args.staged, words=words)
        if args.commits:
            try:
                findings += scan_commits(args.repo, args.commits, words)
            except subprocess.CalledProcessError as error:
                # Never pass a check that could not run.
                parser.error(f"can't read commits {args.commits}: "
                             f"{error.stderr.decode('utf-8', errors='replace').strip()}")
    for finding in findings:
        print(finding, file=sys.stderr)
    if findings:
        print(f"\npublic-guard: {len(findings)} problem(s). This repo is public: move personal "
              f"values to a gitignored *.local file, or add '{ALLOW_MARKER}' to a line that "
              f"is a deliberate example. Rename a file whose name is flagged, and reword a "
              f"flagged commit (`git commit --amend`, or `git rebase -i` for an older one).",
              file=sys.stderr)
        return 1
    source = f"{len(words)} personal word(s)" if words else \
        f"no personal words (add some to {WORDS_FILE})"
    print(f"public-guard: clean ({source}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
