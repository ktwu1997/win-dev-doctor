"""Tests for reporting C++ tools and build backends."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import cpp_tools, dev_tools
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_no_tools_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(cpp_tools.shutil, "which", lambda tool: None)
    assert cpp_tools.CppToolsCheck().run().status is Status.INFO


def test_reports_available_tool_versions(monkeypatch) -> None:
    paths = {tool: f"C:/tools/{tool}.exe" for tool in ("cmake", "ninja", "clang", "ccache", "sccache")}
    monkeypatch.setattr(cpp_tools.shutil, "which", paths.get)

    def run(args, **kwargs):
        executable, flag = args
        assert flag == "--version"
        tool = next(tool for tool, path in paths.items() if path == executable)
        return subprocess.CompletedProcess(args, 0, stdout=f"{tool} version 3.0\noutput", stderr="")

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    result = cpp_tools.CppToolsCheck().run()
    assert result.status is Status.OK
    assert result.details == [f"{tool}: {tool} version 3.0" for tool in paths]


@pytest.mark.parametrize(("have_make", "have_msvc"), [(False, False), (True, False), (False, True)])
def test_checks_for_a_cmake_backend(monkeypatch, have_make, have_msvc) -> None:
    paths = {"cmake": "C:/tools/cmake.exe"}
    if have_make:
        paths["make"] = "C:/tools/make.exe"
    monkeypatch.setattr(cpp_tools.shutil, "which", paths.get)
    monkeypatch.setattr(cpp_tools, "_probe_tool", lambda tool, command: "cmake version 3.30")
    monkeypatch.setattr(cpp_tools, "_visual_studio_has_cpp_tools", lambda: have_msvc)
    assert cpp_tools.CppToolsCheck().run().status is (Status.OK if have_make or have_msvc else Status.WARN)


def test_visual_studio_lookup_requires_cpp_workload(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(cpp_tools.sys, "platform", "win32")
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path))
    expected = str(tmp_path / "Microsoft Visual Studio" / "Installer" / "vswhere.exe")
    monkeypatch.setattr(cpp_tools.shutil, "which", {expected: expected}.get)

    def probe(tool, args):
        assert tool == expected
        assert args == [
            expected,
            "-latest",
            "-products",
            "*",
            "-requires",
            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
            "-property",
            "installationPath",
        ]
        return "C:/VisualStudio"

    monkeypatch.setattr(cpp_tools, "_probe_tool", probe)
    assert cpp_tools._visual_studio_has_cpp_tools()


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["cpp-tools"])] == ["cpp-tools"]
