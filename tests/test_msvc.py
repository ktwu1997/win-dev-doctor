"""Test MSVC discovery using mock PATH and installer data."""

from __future__ import annotations

import pytest

from win_dev_doctor.checks import msvc
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_skips_non_windows_without_queries(monkeypatch) -> None:
    monkeypatch.setattr(msvc.sys, "platform", "linux")
    monkeypatch.setattr(msvc.shutil, "which", lambda command: pytest.fail(f"unexpected lookup of {command}"))
    assert msvc.MsvcCheck().run().status is Status.INFO


def test_matching_compiler_and_linker_are_ready(monkeypatch) -> None:
    monkeypatch.setattr(msvc.sys, "platform", "win32")
    monkeypatch.setattr(
        msvc.shutil, "which", {"cl.exe": "C:/msvc/bin/cl.exe", "link.exe": "C:/msvc/bin/link.exe"}.get
    )
    assert msvc.MsvcCheck().run().status is Status.OK


def test_unrelated_link_executable_is_not_msvc_linker(monkeypatch) -> None:
    monkeypatch.setattr(msvc.sys, "platform", "win32")
    monkeypatch.setattr(
        msvc.shutil, "which", {"cl.exe": "C:/msvc/bin/cl.exe", "link.exe": "C:/git/bin/link.exe"}.get
    )
    result = msvc.MsvcCheck().run()
    assert result.status is Status.WARN
    assert "Developer Command Prompt" in result.fix_hint


def test_installation_is_found_outside_developer_prompt(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(msvc.sys, "platform", "win32")
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path))
    vswhere = str(tmp_path / "Microsoft Visual Studio" / "Installer" / "vswhere.exe")
    monkeypatch.setattr(msvc.shutil, "which", {vswhere: vswhere}.get)

    def probe(binary, argv):
        assert binary == argv[0] == vswhere
        assert "Microsoft.VisualStudio.Component.VC.Tools.x86.x64" in argv
        assert "Microsoft.VisualStudio.Component.VC.Tools.ARM64" in argv
        assert argv[-2:] == ["-property", "installationPath"]
        return "C:/BuildTools"

    monkeypatch.setattr(msvc, "_probe_tool", probe)
    result = msvc.MsvcCheck().run()
    assert result.status is Status.INFO
    assert "MSVC tools found" in result.summary


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["msvc"])] == ["msvc"]
