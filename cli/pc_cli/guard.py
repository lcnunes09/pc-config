"""Public-repo guard: stop personal data and secrets from being committed.

This repo is public and meant to be forked, so anything committed is published
for good. The guard scans tracked files (or, with --staged, exactly what is
about to be committed) and fails if it finds:

- secrets with a known shape (private keys, GitHub/AWS/Anthropic/Google tokens),
- personal data with a known shape (real email addresses, home folders that
  carry a real user name),
- the owner's own "personal words" (names, machine names...).

The personal words can't live in this repo: the list itself would leak them.
They come from a gitignored `.public-guard.local` file (one word per line) and
from the PUBLIC_GUARD_WORDS environment variable, which CI fills from an
encrypted Actions secret. A finding names the rule and the line, never the
personal word itself, because CI logs of a public repo are public too.

A line that must contain a match (documentation of the rule, say) can opt out
with the marker in ALLOW_MARKER.

Run it with `make check-public`, or let the pre-commit hook (`make hooks`) and
CI run it for you.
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
_PLACEHOLDER_USERS = r"(?!(?:username|user|you|your-?name|me|runner|ubuntu|<[^>]*>|\$\w+)(?:[/\\\s'\"`]|$))"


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
        return f"{self.path}:{self.line}: [{self.rule}] {self.message}"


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
    # Any address except placeholders and no-reply addresses, which are made to be public.
    Rule("email", re.compile(
        r"\b[A-Za-z0-9._%+-]+@(?!(?:[A-Za-z0-9-]+\.)*(?:example\.(?:com|org|net)|"
        r"users\.noreply\.github\.com|noreply\.github\.com)\b)"
        r"(?<!\bgit@)(?<!\bnoreply@)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
         "an email address; use you@example.com in examples"),
    Rule("home-path", re.compile(r"(?<![\w.-])/home/" + _PLACEHOLDER_USERS + r"[A-Za-z0-9._-]+/"),
         "a home folder with a real user name; use ~ or $HOME"),
    Rule("windows-user-path", re.compile(
        r"(?:[A-Za-z]:\\Users\\|/mnt/[a-z]/Users/)" + _PLACEHOLDER_USERS + r"[A-Za-z0-9._ -]+",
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


def scan_text(path: str, text: str, words: Sequence[str] = ()) -> List[Finding]:
    word_patterns = [(i + 1, re.compile(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", re.IGNORECASE))
                     for i, w in enumerate(words)]
    findings = []
    for number, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARKER in line:
            continue
        for rule in GENERIC_RULES:
            if rule.pattern.search(line):
                findings.append(Finding(path, number, rule.name, rule.message))
        for index, pattern in word_patterns:
            if pattern.search(line):
                findings.append(Finding(path, number, "personal-word",
                                        f"personal word #{index} from your private list"))
    return findings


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
    return file.read_bytes() if file.is_file() and not file.is_symlink() else None


def scan_repo(repo: Path, staged: bool, words: Sequence[str]) -> List[Finding]:
    findings = []
    for name in _files(repo, staged):
        data = _content(repo, name, staged)
        if data is None or b"\0" in data:  # deleted, a symlink, or binary
            continue
        findings.extend(scan_text(name, data.decode("utf-8", errors="replace"), words))
    return findings


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="public-guard",
        description="Fail if tracked files hold secrets or personal data.")
    parser.add_argument("--staged", action="store_true",
                        help="scan what is about to be committed (used by the pre-commit hook)")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repo to scan")
    args = parser.parse_args(list(argv) if argv is not None else None)

    words = load_personal_words(args.repo / WORDS_FILE)
    findings = scan_repo(args.repo, staged=args.staged, words=words)
    for finding in findings:
        print(finding, file=sys.stderr)
    if findings:
        print(f"\npublic-guard: {len(findings)} problem(s). This repo is public: move personal "
              f"values to a gitignored *.local file, or add '{ALLOW_MARKER}' to a line that "
              f"is a deliberate example.", file=sys.stderr)
        return 1
    source = f"{len(words)} personal word(s)" if words else \
        f"no personal words (add some to {WORDS_FILE})"
    print(f"public-guard: clean ({source}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
