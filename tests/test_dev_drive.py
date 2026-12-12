"""Exercise Dev Drive detection with synthetic local volume responses."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest

from win_dev_doctor.checks import dev_drive
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_skips_off_windows(monkeypatch) -> None:
    monkeypatch.setattr(dev_drive.sys, "platform", "linux")
    monkeypatch.setattr(dev_drive.psutil, "disk_partitions", lambda: pytest.fail("unexpected volume lookup"))
    assert dev_drive.DevDriveCheck().run().status is Status.INFO


@pytest.mark.parametrize(
    ("returncode", "output", "status", "fragment"),
    [
        (0, "This is a trusted developer volume.\n", Status.OK, "detected"),
        (0, "This is not a developer volume.\n", Status.INFO, "No Windows Dev Drive"),
        (5, "Failed to open the volume. Error 5: Access is denied.\n", Status.INFO, "could not be verified"),
        (0, "Unknown localized output\n", Status.INFO, "could not be verified"),
    ],
)
def test_only_queries_refs_and_distinguishes_status(
    monkeypatch, returncode, output, status, fragment
) -> None:
    monkeypatch.setattr(dev_drive.sys, "platform", "win32")
    monkeypatch.setattr(
        dev_drive.psutil,
        "disk_partitions",
        lambda: [
            SimpleNamespace(fstype="NTFS", mountpoint="C:\\"),
            SimpleNamespace(fstype="ReFS", mountpoint="D:\\"),
        ],
    )

    def run(args, **options):
        assert args == ["fsutil", "devdrv", "query", "D:\\"]
        return subprocess.CompletedProcess(args, returncode, output, "")

    monkeypatch.setattr(dev_drive.subprocess, "run", run)
    result = dev_drive.DevDriveCheck().run()
    assert result.status is status
    assert fragment in result.summary


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["dev-drive"])] == ["dev-drive"]
