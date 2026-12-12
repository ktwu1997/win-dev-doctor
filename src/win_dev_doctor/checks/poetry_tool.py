"""Report Poetry availability and local cache usage."""

from __future__ import annotations

from pathlib import Path

from win_dev_doctor.checks.caches import directory_size, format_bytes
from win_dev_doctor.checks.dev_tools import _probe_tool
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class PoetryCheck(BaseCheck):
    id = "poetry"
    name = "Poetry"
    category = "toolchain"
    description = "Report the Poetry version and size of its configured cache and virtualenv directories."
    order = 81

    def run(self) -> CheckResult:
        version = _probe_tool("poetry", ["poetry", "--version"])
        if version is None:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="Poetry is unavailable (poetry --version did not succeed)",
                fix_hint="See https://python-poetry.org/docs/#installation if you use Poetry.",
            )
        cache = _probe_tool("poetry", ["poetry", "config", "cache-dir"])
        virtualenvs = _probe_tool("poetry", ["poetry", "config", "virtualenvs.path"])
        if cache and virtualenvs:
            virtualenvs = virtualenvs.replace("{cache-dir}", cache)

        details = []
        for label, configured_path in (("Cache", cache), ("Virtualenvs", virtualenvs)):
            if not configured_path:
                continue
            path = Path(configured_path).expanduser()
            if path.is_absolute() and path.is_dir():
                details.append(f"{label}: {format_bytes(directory_size(path))}")

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=version,
            details=details,
        )
