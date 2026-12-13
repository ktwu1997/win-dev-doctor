from __future__ import annotations

import subprocess
from types import SimpleNamespace

from typer.testing import CliRunner

from win_dev_doctor.cli import app
from win_dev_doctor.models import CheckResult, Status

runner = CliRunner()


def _sample_check(monkeypatch, status: Status = Status.OK) -> None:
    check = SimpleNamespace(
        id="sample",
        name="Sample",
        category="test",
        run=lambda: CheckResult("sample", "Sample", "test", status, "all good"),
    )
    monkeypatch.setattr("win_dev_doctor.cli.discover_checks", lambda selected: [check])


def _fake_tools(monkeypatch, platform: str, available: set[str]) -> list[tuple[list[str], bytes]]:
    calls: list[tuple[list[str], bytes]] = []
    monkeypatch.setattr("win_dev_doctor.clipboard.sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(
        "win_dev_doctor.clipboard.shutil.which", lambda name: f"/bin/{name}" if name in available else None
    )

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs["input"]))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr("win_dev_doctor.clipboard.subprocess.run", run)
    return calls


def test_check_clipboard_copies_markdown_with_pbcopy(monkeypatch) -> None:
    _sample_check(monkeypatch)
    calls = _fake_tools(monkeypatch, "darwin", {"pbcopy"})
    result = runner.invoke(app, ["check", "--clipboard"])
    assert result.exit_code == 0, result.output
    assert "Copied Markdown report to clipboard (pbcopy)." in result.output
    assert "| OK | Sample" not in result.output
    [(cmd, data)] = calls
    assert cmd == ["/bin/pbcopy"]
    text = data.decode("utf-8")
    assert "| Status | Check | Summary |" in text
    assert "| OK | Sample (`sample`) | all good |" in text


def test_check_clipboard_uses_clip_exe_with_utf16_on_windows(monkeypatch) -> None:
    _sample_check(monkeypatch)
    calls = _fake_tools(monkeypatch, "win32", {"clip.exe"})
    result = runner.invoke(app, ["check", "--markdown", "--clipboard"])
    assert result.exit_code == 0, result.output
    assert "(clip.exe)" in result.output
    [(cmd, data)] = calls
    assert cmd == ["/bin/clip.exe"]
    assert data.decode("utf-16").startswith("| Status | Check | Summary |")


def test_check_clipboard_falls_back_to_xsel_on_linux(monkeypatch) -> None:
    _sample_check(monkeypatch)
    calls = _fake_tools(monkeypatch, "linux", {"xsel"})
    result = runner.invoke(app, ["check", "--clipboard"])
    assert result.exit_code == 0, result.output
    assert calls[0][0] == ["/bin/xsel", "--clipboard", "--input"]


def test_check_clipboard_prefers_xclip_on_linux(monkeypatch) -> None:
    _sample_check(monkeypatch)
    calls = _fake_tools(monkeypatch, "linux", {"xclip", "xsel"})
    result = runner.invoke(app, ["check", "--clipboard"])
    assert result.exit_code == 0, result.output
    assert calls[0][0] == ["/bin/xclip", "-selection", "clipboard"]


def test_check_clipboard_without_tool_fails_clearly(monkeypatch) -> None:
    _sample_check(monkeypatch)
    calls = _fake_tools(monkeypatch, "linux", set())
    result = runner.invoke(app, ["check", "--clipboard"])
    assert result.exit_code == 1
    assert "No clipboard tool found" in result.output
    assert "xclip" in result.output
    assert calls == []


def test_check_clipboard_reports_tool_failure(monkeypatch) -> None:
    _sample_check(monkeypatch)
    _fake_tools(monkeypatch, "darwin", {"pbcopy"})

    def fail(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr("win_dev_doctor.clipboard.subprocess.run", fail)
    result = runner.invoke(app, ["check", "--clipboard"])
    assert result.exit_code == 1
    assert "Could not copy to clipboard" in result.output


def test_check_clipboard_keeps_strict_exit_code(monkeypatch) -> None:
    _sample_check(monkeypatch, Status.WARN)
    calls = _fake_tools(monkeypatch, "darwin", {"pbcopy"})
    result = runner.invoke(app, ["check", "--clipboard", "--strict"])
    assert result.exit_code == 1
    assert "Copied Markdown report" in result.output
    assert len(calls) == 1


def test_check_clipboard_rejects_json(monkeypatch) -> None:
    _sample_check(monkeypatch)
    result = runner.invoke(app, ["check", "--clipboard", "--json"])
    assert result.exit_code == 2
    assert "Cannot be combined" in result.output
