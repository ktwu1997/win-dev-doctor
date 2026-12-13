"""Tests for the Tesseract OCR check."""

from __future__ import annotations

import subprocess

from win_dev_doctor.checks import tesseract
from win_dev_doctor.models import Status

VERSION = "tesseract v5.4.0.20240606"


def test_missing_tesseract_is_information(monkeypatch) -> None:
    monkeypatch.setattr(tesseract.shutil, "which", lambda binary: None)

    result = tesseract.TesseractCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary
    assert result.fix_hint is not None


def test_installed_tesseract_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(tesseract.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(tesseract, "_tesseract_version", lambda: VERSION)

    result = tesseract.TesseractCheck().run()

    assert result.status is Status.OK
    assert VERSION in result.summary


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(tesseract.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    monkeypatch.setattr(tesseract, "_tesseract_version", lambda: None)

    result = tesseract.TesseractCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary


def test_version_reads_first_output_line(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = f"{VERSION}\n leptonica-1.84.1\n  libgif 5.2.2\n"
        stderr = ""

    def run(args, **kwargs):
        assert args == ["tesseract", "--version"]
        return Proc()

    monkeypatch.setattr(tesseract.subprocess, "run", run)

    assert tesseract._tesseract_version() == VERSION


def test_version_falls_back_to_stderr(monkeypatch) -> None:
    class Proc:
        returncode = 0
        stdout = ""
        stderr = f"{VERSION}\n leptonica-1.84.1\n"

    monkeypatch.setattr(tesseract.subprocess, "run", lambda *args, **kwargs: Proc())

    assert tesseract._tesseract_version() == VERSION


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(tesseract.subprocess, "run", lambda *args, **kwargs: Proc())

    assert tesseract._tesseract_version() is None


def test_version_is_none_when_tesseract_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(tesseract.subprocess, "run", fail)

    assert tesseract._tesseract_version() is None


def test_version_is_none_on_timeout(monkeypatch) -> None:
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=["tesseract", "--version"], timeout=3)

    monkeypatch.setattr(tesseract.subprocess, "run", timeout)

    assert tesseract._tesseract_version() is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "tesseract" in {check.id for check in discover_checks()}
