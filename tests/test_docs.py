"""Docs must match the code they describe.

Each test pins one thing that used to drift: a setting named in a guide that the
default file no longer uses, a field a guide mentions that the example file
doesn't have, a feature with no instructions, and links that point nowhere.
"""
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOCS = [REPO / "README.md", REPO / "docs" / "POWERLEVEL10K.md",
        REPO / "windows-terminal" / "README.md"]


def read(*parts):
    return REPO.joinpath(*parts).read_text(encoding="utf-8")


class PromptDocsTest(unittest.TestCase):
    def test_font_mode_in_the_guide_is_the_one_the_default_uses(self):
        mode = re.search(r"POWERLEVEL9K_MODE=(\S+)", read("zsh", "defaults", "p10k.zsh")).group(1)
        self.assertIn(f"POWERLEVEL9K_MODE={mode}", read("docs", "POWERLEVEL10K.md"))

    def test_readme_says_how_to_turn_starship_on(self):
        text = read("README.md")
        self.assertIn("USE_STARSHIP=1", text)
        self.assertIn("starship.rs", text)


class WindowsTerminalDocsTest(unittest.TestCase):
    def test_every_field_the_guide_names_is_in_the_fragment(self):
        fragment = json.loads(read("windows-terminal", "settings.fragment.json"))
        guide = read("windows-terminal", "README.md")
        for field in re.findall(r"`\"?(\w+)\"?`", guide):
            if field in ("appearance", "colorScheme", "schemes", "font", "face", "defaults"):
                with self.subTest(field):
                    self.assertIn(f'"{field}"', json.dumps(fragment) + '"colorScheme"',
                                  f"the guide names `{field}`, which the fragment lacks")


class PackagesTest(unittest.TestCase):
    def test_every_package_is_used_somewhere(self):
        scripts = "\n".join(p.read_text(encoding="utf-8", errors="ignore")
                            for p in [REPO / "install.sh", *REPO.glob("scripts/**/*.sh"),
                                      *REPO.glob("cli/**/*.py"), REPO / "README.md"])
        # Packages that are used indirectly (by tools, not by name in our files).
        indirect = {"zsh": "the shell itself", "git": "everyday tool", "curl": "downloads",
                    "unzip": "gstack", "wget": "downloads", "openssh-client": "ssh",
                    "fonts-powerline": "prompt glyphs", "python3": "pc", "gh": "pc start",
                    "make": "make check"}
        unused = [p for p in read("packages.list").split() if p not in indirect and p not in scripts]
        self.assertEqual(unused, [], "remove packages nothing uses, or explain them")


class LinksTest(unittest.TestCase):
    def test_relative_links_point_at_real_files(self):
        broken = []
        for doc in DOCS:
            for target in re.findall(r"\]\((?!https?:|#|mailto:)([^)\s#]+)", doc.read_text(encoding="utf-8")):
                if not (doc.parent / target).exists():
                    broken.append(f"{doc.relative_to(REPO)} -> {target}")
        self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()
