"""Tests for the Scoop PATH lookup."""

from __future__ import annotations

import pytest

from win_dev_doctor.checks import scoop
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


@pytest.mark.parametrize(("path", "status"), [("C:/scoop/shims/scoop.cmd", Status.OK), (None, Status.INFO)])
def test_scoop_path(monkeypatch, path, status) -> None:
    def which(name):
        assert name == "scoop"
        return path

    monkeypatch.setattr(scoop.shutil, "which", which)
    assert scoop.ScoopCheck().run().status is status


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["scoop"])] == ["scoop"]
