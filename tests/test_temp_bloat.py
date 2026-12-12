"""Exercise stale TEMP sizing without creating large fixtures."""

from __future__ import annotations

import os
import time

import pytest

from win_dev_doctor.checks import temp_bloat
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_skips_non_windows(monkeypatch) -> None:
    monkeypatch.setattr(temp_bloat.sys, "platform", "linux")
    monkeypatch.setattr(temp_bloat, "directory_size", lambda *a, **kw: pytest.fail("unexpected TEMP scan"))
    assert temp_bloat.TempBloatCheck().run().status is Status.INFO


def test_skips_unavailable_temp(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(temp_bloat.sys, "platform", "win32")
    monkeypatch.setenv("TEMP", str(tmp_path / "missing"))
    assert temp_bloat.TempBloatCheck().run().status is Status.INFO


@pytest.mark.parametrize(("old_bytes", "status"), [(4, Status.OK), (5, Status.WARN)])
def test_warns_only_above_stale_size_threshold(monkeypatch, tmp_path, old_bytes, status) -> None:
    monkeypatch.setattr(temp_bloat.sys, "platform", "win32")
    monkeypatch.setenv("TEMP", str(tmp_path))
    monkeypatch.setattr(temp_bloat, "_WARN_BYTES", 4)
    old_file = tmp_path / "stale.txt"
    old_file.write_bytes(b"x" * old_bytes)
    old_timestamp = time.time() - 35 * 86400
    os.utime(old_file, (old_timestamp, old_timestamp))
    (tmp_path / "fresh.txt").write_bytes(b"do not include my size")

    result = temp_bloat.TempBloatCheck().run()
    assert result.status is status
    assert f"{old_bytes} B" in result.summary
    assert old_file.read_bytes() == b"x" * old_bytes


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["temp-bloat"])] == ["temp-bloat"]
