"""Copy text to the system clipboard with the platform's own command-line tool."""

from __future__ import annotations

import shutil
import subprocess
import sys

_LINUX_TOOLS = (
    ("xclip", "-selection", "clipboard"),
    ("xsel", "--clipboard", "--input"),
    ("wl-copy",),
)


class ClipboardError(RuntimeError):
    """Raised when no clipboard tool is available or the copy fails."""


def _clipboard_command() -> tuple[str, list[str]]:
    if sys.platform == "win32":
        candidates: tuple[tuple[str, ...], ...] = (("clip.exe",),)
    elif sys.platform == "darwin":
        candidates = (("pbcopy",),)
    else:
        candidates = _LINUX_TOOLS
    for name, *args in candidates:
        path = shutil.which(name)
        if path:
            return name, [path, *args]
    names = ", ".join(tool[0] for tool in candidates)
    raise ClipboardError(f"No clipboard tool found (looked for {names}).")


def copy_to_clipboard(text: str) -> str:
    """Copy text and return the name of the tool that received it."""
    name, cmd = _clipboard_command()
    # clip.exe reads BOM-less input in the console code page; UTF-16 with a BOM keeps non-ASCII text intact.
    data = text.encode("utf-16") if sys.platform == "win32" else text.encode("utf-8")
    try:
        subprocess.run(cmd, input=data, check=True, timeout=10, capture_output=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ClipboardError(f"Could not copy to clipboard: {exc}") from exc
    return name
