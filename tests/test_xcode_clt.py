"""Test macOS command-line tool selection with temporary directories."""

from __future__ import annotations

import pytest

from win_dev_doctor.checks import xcode_clt
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_skips_without_macOS(monkeypatch, platform) -> None:
    monkeypatch.setattr(xcode_clt.sys, "platform", platform)
    monkeypatch.setattr(
        xcode_clt.shutil, "which", lambda command: pytest.fail("unexpected xcode-select lookup")
    )
    assert xcode_clt.XcodeCltCheck().run().status is Status.INFO


@pytest.mark.parametrize("exists", [True, False])
def test_selected_path_must_be_an_existing_directory(monkeypatch, tmp_path, exists) -> None:
    monkeypatch.setattr(xcode_clt.sys, "platform", "darwin")
    executable = "/usr/bin/xcode-select"
    monkeypatch.setattr(xcode_clt.shutil, "which", {"xcode-select": executable}.get)
    selected = tmp_path / "Xcode Beta.app" / "Contents" / "Developer"
    if exists:
        selected.mkdir(parents=True)

    def probe(name, command):
        assert name == "xcode-select"
        assert command == [executable, "-p"]
        return str(selected)

    monkeypatch.setattr(xcode_clt, "_probe_tool", probe)
    assert xcode_clt.XcodeCltCheck().run().status is (Status.OK if exists else Status.WARN)


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["xcode-clt"])] == ["xcode-clt"]
