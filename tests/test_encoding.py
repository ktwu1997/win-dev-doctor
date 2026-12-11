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
    result = encoding.EncodingCheck().run()
    assert result.status is expected
    assert "PYTHONUTF8=1" in result.details[0]
    if expected is Status.WARN:
        assert "chcp 65001" in result.fix_hint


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
