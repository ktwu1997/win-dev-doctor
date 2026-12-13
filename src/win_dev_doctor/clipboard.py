"""Copy text to the system clipboard using the platform's own command-line tool."""

from __future__ import annotations

import shutil
import subprocess
import sys


class ClipboardError(RuntimeError):
    """Raised when no clipboard backend exists or the copy itself fails."""


def clipboard_command() -> list[str] | None:
    """Return the command that reads stdin into the clipboard, or None if absent."""
    if sys.platform.startswith("win"):
        return ["clip"]
    if sys.platform == "darwin":
        return ["pbcopy"]
    if shutil.which("wl-copy"):
        return ["wl-copy"]
    if shutil.which("xclip"):
        return ["xclip", "-selection", "clipboard"]
    if shutil.which("xsel"):
        return ["xsel", "--clipboard", "--input"]
    return None


def _payload(text: str) -> bytes:
    # clip.exe reads stdin as UTF-16 on Windows, which keeps non-ASCII summaries
    # intact; a BOM is omitted because clip.exe would copy it into the text.
    if sys.platform.startswith("win"):
        return text.encode("utf-16-le")
    return text.encode("utf-8")


def copy_to_clipboard(text: str) -> None:
    """Copy ``text`` to the clipboard, raising ClipboardError on any failure."""
    command = clipboard_command()
    if command is None:
        raise ClipboardError(
            "No clipboard tool found. Install xclip, xsel, or wl-copy, "
            "or use --markdown and copy it yourself."
        )
    try:
        subprocess.run(
            command,
            input=_payload(text),
            check=True,
            timeout=10,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ClipboardError(f"Clipboard copy failed: {exc}") from exc
