"""Tests for the OneDrive workspace check."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from win_dev_doctor.checks import onedrive
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def _windows(monkeypatch) -> None:
    monkeypatch.setattr(onedrive.sys, "platform", "win32")
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(name, raising=False)


def test_skips_non_windows(monkeypatch) -> None:
    monkeypatch.setattr(onedrive.sys, "platform", "linux")
    monkeypatch.setattr(onedrive, "_workspace_folders", lambda: pytest.fail("unexpected registry read"))
    assert onedrive.OneDriveCheck().run().status is Status.INFO


def test_skips_when_no_roots_are_configured(monkeypatch) -> None:
    _windows(monkeypatch)
    assert onedrive.OneDriveCheck().run().status is Status.INFO


def test_warns_about_active_and_redirected_folders(monkeypatch, tmp_path) -> None:
    _windows(monkeypatch)
    root = tmp_path / "OneDrive"
    monkeypatch.setenv("OneDriveConsumer", str(root))
    monkeypatch.setattr(
        onedrive,
        "_workspace_folders",
        lambda: {
            "Current directory": root / "apps" / "example",
            "Desktop": tmp_path / "OneDrive-backup" / "Desktop",
            "Documents": root / "Documents",
        },
    )
    result = onedrive.OneDriveCheck().run()
    assert result.status is Status.WARN
    assert result.details == ["Current directory", "Documents"]


def test_directory_with_shared_prefix_is_outside_onedrive(monkeypatch, tmp_path) -> None:
    _windows(monkeypatch)
    monkeypatch.setenv("OneDrive", str(tmp_path / "OneDrive"))
    monkeypatch.setattr(
        onedrive, "_workspace_folders", lambda: {"Current directory": tmp_path / "OneDrive-backup"}
    )
    assert onedrive.OneDriveCheck().run().status is Status.OK


def test_reads_redirected_documents_even_when_desktop_is_missing(monkeypatch, tmp_path) -> None:
    key = MagicMock()
    documents = tmp_path / "OneDrive" / "Documents"

    def query_value(handle, name):
        assert handle is key
        if name == "Desktop":
            raise FileNotFoundError
        assert name == "Personal"
        return str(documents), 1

    monkeypatch.setitem(
        sys.modules,
        "winreg",
        SimpleNamespace(
            HKEY_CURRENT_USER=object(),
            OpenKey=lambda *args: key,
            QueryValueEx=query_value,
        ),
    )
    monkeypatch.chdir(tmp_path)
    assert onedrive._workspace_folders() == {"Current directory": tmp_path, "Documents": documents}


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["onedrive"])] == ["onedrive"]
