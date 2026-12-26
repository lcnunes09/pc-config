"""How file and folder paths are shown to the person."""
from pathlib import Path


def home_relative(path: Path) -> str:
    """~/dev instead of the full home folder path; other paths as they are."""
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)
