"""Tests for read-only reboot checks against mocked registry values."""

from __future__ import annotations

import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from win_dev_doctor.checks import pending_reboot
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def _registry(monkeypatch, entries):
    monkeypatch.setattr(pending_reboot.sys, "platform", "win32")
    root = object()

    def open_key(hive, path, reserved, access):
        assert hive is root and reserved == 0 and access == 3
        value = entries.get(path.rsplit("\\", 1)[-1], FileNotFoundError())
        if isinstance(value, OSError):
            raise value
        return nullcontext(value)

    def query_value(key, name):
        assert name == "PendingFileRenameOperations"
        if key is None:
            raise FileNotFoundError
        return key, 7

    monkeypatch.setitem(
        sys.modules,
        "winreg",
        SimpleNamespace(
            HKEY_LOCAL_MACHINE=root,
            KEY_READ=1,
            KEY_WOW64_64KEY=2,
            REG_MULTI_SZ=7,
            OpenKey=open_key,
            QueryValueEx=query_value,
        ),
    )


def test_skips_non_windows(monkeypatch) -> None:
    monkeypatch.setattr(pending_reboot.sys, "platform", "linux")
    assert pending_reboot.PendingRebootCheck().run().status is Status.INFO


@pytest.mark.parametrize("entries", [[], None, [""]])
def test_missing_or_empty_indicators_are_clear(monkeypatch, entries) -> None:
    _registry(monkeypatch, {"Session Manager": entries})
    assert pending_reboot.PendingRebootCheck().run().status is Status.OK


@pytest.mark.parametrize(
    ("key", "value", "indicator"),
    [
        ("RebootPending", True, "Component Based Servicing"),
        ("RebootRequired", True, "Windows Update"),
        ("Session Manager", ["a-temporary-file", ""], "Pending file rename operations"),
    ],
)
def test_each_indicator_warns(monkeypatch, key, value, indicator) -> None:
    _registry(monkeypatch, {key: value})
    result = pending_reboot.PendingRebootCheck().run()
    assert result.status is Status.WARN
    assert result.details == [indicator]


def test_inaccessible_key_does_not_report_a_clean_state(monkeypatch) -> None:
    _registry(monkeypatch, {"RebootRequired": PermissionError()})
    result = pending_reboot.PendingRebootCheck().run()
    assert result.status is Status.INFO
    assert result.details == ["Could not read: Windows Update"]


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["pending-reboot"])] == ["pending-reboot"]
