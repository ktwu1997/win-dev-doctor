"""Check that Tesseract OCR is on PATH."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _tesseract_version() -> str | None:
    try:
        proc = subprocess.run(
            ["tesseract", "--version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    output = (proc.stdout or proc.stderr).strip()
    return output.splitlines()[0] if output else None


class TesseractCheck(BaseCheck):
    id = "tesseract"
    name = "Tesseract OCR"
    category = "toolchain"
    description = "Check whether Tesseract OCR is on PATH and report its version."
    order = 60

    def run(self) -> CheckResult:
        if not shutil.which("tesseract"):
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Tesseract OCR is not installed or not on PATH (skipped)",
                fix_hint=(
                    "Install Tesseract OCR with `winget install UB-Mannheim.TesseractOCR` "
                    "and ensure its executable directory is on PATH."
                ),
            )

        version = _tesseract_version()
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary="Tesseract OCR is on PATH but `tesseract --version` could not be read",
                fix_hint=(
                    "Run `tesseract --version` in a terminal to see the error, "
                    "or reinstall Tesseract OCR."
                ),
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"Tesseract OCR is installed ({version})",
        )
