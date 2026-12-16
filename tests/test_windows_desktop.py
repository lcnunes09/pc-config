"""Checks for the Windows desktop app (windows-desktop/) that run on Linux CI.

The app itself only runs on Windows, so these tests guard the mistakes that
can be caught without Windows: a file the installer forgets to copy, an
ambience track whose route and download don't agree, and syntax errors in the
JavaScript and PowerShell files.
"""
import json
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "windows-desktop"

# Files that are in the folder but are not copied to the installed app:
# the installer itself, its inputs, and documentation.
INSTALL_ONLY = {"install.ps1", "Launcher.cs", "README.md", "ambience.json", "profile.example.json"}


def installer_file_list() -> set:
    """The names in install.ps1's `$files = @(...)` list."""
    text = (APP / "install.ps1").read_text()
    block = re.search(r"\$files = @\((.*?)\)", text, re.S)
    return set(re.findall(r"'([^']+)'", block.group(1)))


class InstallerCopiesEverythingTest(unittest.TestCase):
    def test_every_runtime_file_is_copied(self):
        """The old tray installer forgot SsdTemperature.ps1; this catches that kind of slip."""
        in_folder = {p.name for p in APP.iterdir() if p.is_file()} - INSTALL_ONLY
        self.assertEqual(installer_file_list(), in_folder)

    def test_installer_does_not_reach_into_other_folders(self):
        """The desktop app stands alone now; it must not need windows-tray/."""
        self.assertNotIn("windows-tray", (APP / "install.ps1").read_text())


class AmbienceManifestTest(unittest.TestCase):
    def setUp(self):
        self.tracks = json.loads((APP / "ambience.json").read_text())["tracks"]

    def test_each_track_is_pinned_to_a_hash_and_an_https_url(self):
        for track in self.tracks:
            self.assertRegex(track["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(track["url"].startswith("https://commons.wikimedia.org/"), track["url"])

    def test_server_serves_exactly_the_downloaded_tracks(self):
        server = (APP / "server.cjs").read_text()
        routes = set(re.findall(r"'/ambience/([^']+)'", server))
        self.assertEqual(routes, {t["file"] for t in self.tracks})

    def test_audio_is_not_stored_in_git(self):
        self.assertFalse((APP / "ambience").exists())


class SyntaxTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_javascript_parses(self):
        for path in sorted(APP.glob("*.*js")):
            with self.subTest(path.name):
                result = subprocess.run(["node", "--check", str(path)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell (pwsh) is not installed")
    def test_powershell_parses(self):
        # The file path goes in through an environment variable, never pasted
        # into the script text (pwsh -Command does not fill $args).
        script = ("$errors = $null; $null = [System.Management.Automation.Language.Parser]::"
                  "ParseFile($env:PS_FILE, [ref]$null, [ref]$errors); "
                  "$errors | ForEach-Object { $_.ToString() }; exit $errors.Count")
        for path in sorted(APP.glob("*.ps1")):
            with self.subTest(path.name):
                result = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
                                        env={**os.environ, "PS_FILE": str(path)},
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
