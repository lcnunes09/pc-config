"""ANSI colours for terminal output, shared by every `pc` screen.

One small class instead of colour codes sprinkled around: each renderer asks
for style.bold(...) etc., and colour can be switched off in one place
(--no-color, or when the output is piped to a file).
"""
CODES = {
    "bold": "\033[1m", "dim": "\033[2m", "red": "\033[31m", "green": "\033[32m",
    "yellow": "\033[33m", "cyan": "\033[36m",
}
RESET = "\033[0m"


class Style:
    def __init__(self, enabled: bool):
        self.enabled = enabled

    def paint(self, name: str, text: str) -> str:
        return f"{CODES[name]}{text}{RESET}" if self.enabled else text

    def bold(self, text: str) -> str:
        return self.paint("bold", text)

    def dim(self, text: str) -> str:
        return self.paint("dim", text)

    def cyan(self, text: str) -> str:
        return self.paint("cyan", text)
