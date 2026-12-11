"""Test Maven and Gradle discovery and version reporting."""

from __future__ import annotations

import subprocess

from win_dev_doctor.checks import jvm_build
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_no_build_tools_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(jvm_build.shutil, "which", lambda binary: None)
    assert jvm_build.JvmBuildCheck().run().status is Status.INFO


def test_reports_both_versions_from_resolved_paths(monkeypatch) -> None:
    outputs = {
        "C:/Tools/mvn.cmd": "\x1b[1mApache Maven 3.9.12\x1b[0m\nMaven home: C:/Tools",
        "C:/Tools/gradle.bat": "\n--------------------\nGradle 9.1.0\n--------------------\n",
    }
    paths = {"mvn": "C:/Tools/mvn.cmd", "gradle": "C:/Tools/gradle.bat"}
    monkeypatch.setattr(jvm_build.shutil, "which", paths.get)

    def run(command, **kwargs):
        assert command[1] == "--version"
        assert kwargs["timeout"] == 3
        return subprocess.CompletedProcess(command, 0, stdout=outputs[command[0]], stderr="")

    monkeypatch.setattr(jvm_build.subprocess, "run", run)

    result = jvm_build.JvmBuildCheck().run()
    assert result.status is Status.OK
    assert result.summary == "Apache Maven 3.9.12, Gradle 9.1.0"


def test_unreadable_version_preserves_other_result(monkeypatch) -> None:
    monkeypatch.setattr(jvm_build.shutil, "which", lambda binary: f"C:/Tools/{binary}.cmd")
    monkeypatch.setattr(
        jvm_build,
        "_version_line",
        lambda path, prefix: None if prefix.startswith("Apache") else "Gradle 9.1.0",
    )

    result = jvm_build.JvmBuildCheck().run()
    assert result.status is Status.WARN
    assert "Maven" in result.summary
    assert result.details == ["Gradle 9.1.0"]


def test_jvm_build_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["jvm-build"])] == ["jvm-build"]
