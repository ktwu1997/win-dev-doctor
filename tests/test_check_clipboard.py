"""Tests for `wdd check --clipboard` and the clipboard backends behind it."""

from __future__ import annotations

import codecs
import re

import pytest
from typer.testing import CliRunner

from win_dev_doctor import cli, clipboard
from win_dev_doctor.cli import app
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def plain(text: str) -> str:
    """Drop Rich's colour codes so assertions survive a colour-capable terminal."""
    return _ANSI.sub("", text)


class FastCheck(BaseCheck):
    id = "fast"
    name = "Fast"
    category = "test"

    def run(self) -> CheckResult:
        return CheckResult(self.id, self.name, self.category, Status.OK, "fast result")


@pytest.fixture
def one_fast_check(monkeypatch):
    monkeypatch.setattr(cli, "discover_checks", lambda selected: [FastCheck()])


def test_windows_uses_clip_and_passes_utf16(monkeypatch) -> None:
    monkeypatch.setattr(clipboard.sys, "platform", "win32")
    calls = {}

    def fake_run(command, **kwargs):
        calls["command"] = command
        calls["input"] = kwargs["input"]

    monkeypatch.setattr(clipboard.subprocess, "run", fake_run)

    clipboard.copy_to_clipboard("héllo ✓")

    assert calls["command"] == ["clip"]
    assert not calls["input"].startswith(codecs.BOM_UTF16_LE)
    assert calls["input"].decode("utf-16-le") == "héllo ✓"


def test_macos_uses_pbcopy(monkeypatch) -> None:
    monkeypatch.setattr(clipboard.sys, "platform", "darwin")
    seen = {}

    def fake_run(command, **kwargs):
        seen.update(cmd=command, data=kwargs["input"])

    monkeypatch.setattr(clipboard.subprocess, "run", fake_run)

    clipboard.copy_to_clipboard("plain")

    assert seen["cmd"] == ["pbcopy"]
    assert seen["data"] == b"plain"


@pytest.mark.parametrize(
    ("found", "expected"),
    [
        ("wl-copy", ["wl-copy"]),
        ("xclip", ["xclip", "-selection", "clipboard"]),
        ("xsel", ["xsel", "--clipboard", "--input"]),
    ],
)
def test_linux_backends(monkeypatch, found: str, expected: list[str]) -> None:
    monkeypatch.setattr(clipboard.sys, "platform", "linux")
    monkeypatch.setattr(clipboard.shutil, "which", lambda name: f"/usr/bin/{name}" if name == found else None)

    assert clipboard.clipboard_command() == expected


def test_linux_without_backend_raises(monkeypatch) -> None:
    monkeypatch.setattr(clipboard.sys, "platform", "linux")
    monkeypatch.setattr(clipboard.shutil, "which", lambda name: None)

    assert clipboard.clipboard_command() is None
    with pytest.raises(clipboard.ClipboardError, match="xclip"):
        clipboard.copy_to_clipboard("text")


def test_backend_failure_is_wrapped(monkeypatch) -> None:
    monkeypatch.setattr(clipboard.sys, "platform", "win32")

    def boom(command, **kwargs):
        raise OSError("clip is missing")

    monkeypatch.setattr(clipboard.subprocess, "run", boom)

    with pytest.raises(clipboard.ClipboardError, match="copy failed"):
        clipboard.copy_to_clipboard("text")


def test_clipboard_copies_markdown_without_echoing_it(monkeypatch, one_fast_check) -> None:
    copied = {}
    monkeypatch.setattr(clipboard, "copy_to_clipboard", lambda text: copied.update(text=text))

    result = CliRunner().invoke(app, ["check", "--clipboard"])

    assert result.exit_code == 0
    assert copied["text"].startswith("| Status | Check | Summary |")
    assert "Fast" in copied["text"]
    assert "Copied" in result.output
    assert "| Status |" not in result.output


def test_clipboard_with_markdown_echoes_and_copies(monkeypatch, one_fast_check) -> None:
    copied = {}
    monkeypatch.setattr(clipboard, "copy_to_clipboard", lambda text: copied.update(text=text))

    result = CliRunner().invoke(app, ["check", "--markdown", "--clipboard"])

    assert result.exit_code == 0
    assert copied["text"].startswith("| Status | Check | Summary |")
    assert "| Status |" in result.output


def test_clipboard_failure_exits_two(monkeypatch, one_fast_check) -> None:
    def unavailable(text):
        raise clipboard.ClipboardError("No clipboard tool found.")

    monkeypatch.setattr(clipboard, "copy_to_clipboard", unavailable)

    result = CliRunner().invoke(app, ["check", "--clipboard"])

    assert result.exit_code == 2
    assert "No clipboard tool found." in result.output


def test_clipboard_rejects_json_output(monkeypatch, one_fast_check) -> None:
    result = CliRunner().invoke(app, ["check", "--clipboard", "--json"])

    assert result.exit_code == 2
    assert "Copies the Markdown report only" in plain(result.output)
