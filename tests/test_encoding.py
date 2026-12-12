"""Exercise the console check without changing the machine's code page."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import encoding
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


@pytest.mark.parametrize(
    "code_page, expected",
    [(65001, Status.OK), (1251, Status.WARN), (1252, Status.WARN), (None, Status.INFO)],
)
def test_console_code_page_and_python_settings(monkeypatch, code_page, expected) -> None:
    monkeypatch.setattr(encoding.sys, "platform", "win32")
    monkeypatch.setattr(encoding, "_console_code_page", lambda: code_page)
    monkeypatch.setenv("PYTHONUTF8", "1")
    monkeypatch.setattr(encoding.shutil, "which", lambda name: None)
    monkeypatch.delenv("WT_SESSION", raising=False)
    result = encoding.EncodingCheck().run()
    assert result.status is expected
    assert "PYTHONUTF8=1" in result.details[0]
    if expected is Status.WARN:
        assert "chcp 65001" in result.fix_hint


WT_PATH = r"C:\Users\dev\AppData\Local\Microsoft\WindowsApps\wt.exe"


@pytest.mark.parametrize(
    "wt_path, session, detail",
    [
        (WT_PATH, "abc", "Windows Terminal (wt.exe) is installed and this shell runs inside it"),
        (WT_PATH, None, "Windows Terminal (wt.exe) is installed, but this shell does not run inside it"),
        (None, "abc", "This shell runs inside Windows Terminal, but wt.exe is not on PATH"),
        (None, None, "Windows Terminal (wt.exe) is not on PATH"),
    ],
)
def test_windows_terminal_detail(monkeypatch, wt_path, session, detail) -> None:
    monkeypatch.setattr(encoding.sys, "platform", "win32")
    monkeypatch.setattr(encoding, "_console_code_page", lambda: 65001)
    monkeypatch.setattr(encoding.shutil, "which", lambda name: wt_path if name == "wt" else None)
    if session is None:
        monkeypatch.delenv("WT_SESSION", raising=False)
    else:
        monkeypatch.setenv("WT_SESSION", session)
    result = encoding.EncodingCheck().run()
    assert result.status is Status.OK
    assert detail in result.details


@pytest.mark.parametrize(
    "wt_path, session, hint",
    [
        (None, None, "winget install Microsoft.WindowsTerminal"),
        (WT_PATH, None, "start tools from Windows Terminal (wt)"),
        (WT_PATH, "abc", None),
    ],
)
def test_legacy_code_page_hint_points_to_windows_terminal(monkeypatch, wt_path, session, hint) -> None:
    monkeypatch.setattr(encoding.sys, "platform", "win32")
    monkeypatch.setattr(encoding, "_console_code_page", lambda: 437)
    monkeypatch.setattr(encoding.shutil, "which", lambda name: wt_path if name == "wt" else None)
    if session is None:
        monkeypatch.delenv("WT_SESSION", raising=False)
    else:
        monkeypatch.setenv("WT_SESSION", session)
    result = encoding.EncodingCheck().run()
    assert result.status is Status.WARN
    assert "chcp 65001" in result.fix_hint
    if hint is None:
        assert "Windows Terminal" not in result.fix_hint
    else:
        assert hint in result.fix_hint


def test_code_page_parser_ignores_localised_label(monkeypatch) -> None:
    def run(command, **kwargs):
        assert command[1:] == ["/d", "/c", "chcp"]
        return subprocess.CompletedProcess(command, 0, stdout=b"\x80ctive code page: 1251\r\n")

    monkeypatch.setattr(encoding.subprocess, "run", run)
    assert encoding._console_code_page() == 1251


def test_other_platforms_skip_chcp(monkeypatch) -> None:
    monkeypatch.setattr(encoding.sys, "platform", "linux")
    monkeypatch.setattr(encoding, "_console_code_page", lambda: pytest.fail("unexpected Windows command"))
    assert encoding.EncodingCheck().run().status is Status.INFO


def test_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["encoding"])] == ["encoding"]
