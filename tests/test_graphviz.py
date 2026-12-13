"""Tests for the Graphviz check."""

from __future__ import annotations

from win_dev_doctor.checks import graphviz
from win_dev_doctor.models import Status

VERSION = "dot - graphviz version 12.2.1 (20241206.2353)"


def test_missing_dot_is_information(monkeypatch) -> None:
    monkeypatch.setattr(graphviz.shutil, "which", lambda binary: None)

    result = graphviz.GraphvizCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary
    assert "Graphviz\\bin" in result.fix_hint


def test_installed_dot_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(graphviz.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(graphviz, "_dot_version", lambda: VERSION)

    result = graphviz.GraphvizCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(graphviz.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(graphviz, "_dot_version", lambda: None)

    result = graphviz.GraphvizCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_reads_stderr(monkeypatch) -> None:
    calls = []

    class Proc:
        returncode = 0
        stdout = ""
        stderr = f"{VERSION}\n"

    def fake_run(args, **kwargs):
        calls.append(args)
        return Proc()

    monkeypatch.setattr(graphviz.subprocess, "run", fake_run)

    assert graphviz._dot_version() == VERSION
    assert calls == [["dot", "-V"]]


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(graphviz.subprocess, "run", lambda *args, **kwargs: Proc())

    assert graphviz._dot_version() is None


def test_version_is_none_when_dot_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(graphviz.subprocess, "run", fail)

    assert graphviz._dot_version() is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "graphviz" in {check.id for check in discover_checks()}
