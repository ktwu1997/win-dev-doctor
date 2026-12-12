"""Free disk space diagnostics for shared and separate Windows drives."""

from pathlib import PureWindowsPath
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from win_dev_doctor.checks import disk_space
from win_dev_doctor.models import Status

GIB = 1024**3


@pytest.fixture
def usage(monkeypatch):
    monkeypatch.setattr(disk_space.sys, "platform", "win32")
    monkeypatch.setenv("SYSTEMDRIVE", "E:")
    monkeypatch.setattr(disk_space.os, "getcwd", lambda: r"D:\work")
    mock = Mock()
    monkeypatch.setattr(disk_space.shutil, "disk_usage", mock)
    return mock


def test_same_drive_at_threshold_is_checked_once(monkeypatch, usage):
    monkeypatch.setattr(disk_space.os, "getcwd", lambda: r"e:\work")
    usage.return_value = SimpleNamespace(total=100 * GIB, free=15 * GIB)
    assert disk_space.DiskSpaceCheck().run().status is Status.OK
    usage.assert_called_once_with(PureWindowsPath("E:/"))


@pytest.mark.parametrize(
    ("free", "status", "summary"),
    [
        (15 * GIB, Status.OK, "At least 15 GB and 10% free on each drive"),
        (15 * GIB - 1, Status.WARN, "Low free space on E:\\ (less than 15 GB)"),
    ],
)
def test_absolute_floor_is_15_gib(monkeypatch, usage, free, status, summary):
    monkeypatch.setattr(disk_space.os, "getcwd", lambda: r"E:\work")
    usage.return_value = SimpleNamespace(total=100 * GIB, free=free)
    result = disk_space.DiskSpaceCheck().run()
    assert result.status is status
    assert result.summary == summary


@pytest.mark.parametrize(("system", "workspace", "low_drive"), [(14, 20, "E:"), (20, 14, "D:")])
def test_warns_for_either_drive(usage, system, workspace, low_drive):
    usage.side_effect = [
        SimpleNamespace(total=50 * GIB, free=system * GIB),
        SimpleNamespace(total=50 * GIB, free=workspace * GIB),
    ]
    result = disk_space.DiskSpaceCheck().run()
    assert usage.call_args_list == [call(PureWindowsPath("E:/")), call(PureWindowsPath("D:/"))]
    assert result.status is Status.WARN
    assert low_drive in result.summary


@pytest.mark.parametrize(("free", "expected"), [(20 * GIB, Status.INFO), (15 * GIB - 1, Status.WARN)])
def test_unreadable_drive_does_not_hide_other_result(usage, free, expected):
    usage.side_effect = [PermissionError("access denied"), SimpleNamespace(total=100 * GIB, free=free)]
    result = disk_space.DiskSpaceCheck().run()
    assert result.status is expected
    assert "E:" in result.details[0] and "access denied" in result.details[0]


@pytest.mark.parametrize(
    ("total", "free", "status", "tripped", "not_tripped"),
    [
        (1000 * GIB, 50 * GIB, Status.WARN, ["10%"], ["15 GB"]),
        (50 * GIB, 14 * GIB, Status.WARN, ["15 GB"], ["10%"]),
        (50 * GIB, 4 * GIB, Status.WARN, ["15 GB", "10%"], []),
        (200 * GIB, 20 * GIB, Status.OK, [], []),
    ],
)
def test_relative_threshold_and_message_name_what_tripped(
    monkeypatch, usage, total, free, status, tripped, not_tripped
):
    monkeypatch.setattr(disk_space.os, "getcwd", lambda: r"E:\work")
    usage.return_value = SimpleNamespace(total=total, free=free)
    result = disk_space.DiskSpaceCheck().run()
    assert result.status is status
    for text in tripped:
        assert text in result.summary
    for text in not_tripped:
        assert text not in result.summary
