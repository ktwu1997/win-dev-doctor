"""Check that JS package managers' global executable directories are on Windows PATH."""

from __future__ import annotations

import ntpath
import os
import shutil
import subprocess
import sys

from win_dev_doctor.models import BaseCheck, CheckResult, Status
from win_dev_doctor.tool_lookup import split_path_entries

_COMMANDS = (
    ("npm", "prefix", "-g"),
    ("pnpm", "bin", "-g"),
    ("yarn", "global", "bin"),  # Yarn Classic only; modern Yarn has no global installs.
)


def _path_key(path: str) -> str:
    return ntpath.normcase(ntpath.normpath(ntpath.expandvars(path.strip().strip('"'))))


def _global_bin(executable: str, flags: tuple[str, ...]) -> str | None:
    # A package manager may be a Corepack shim. This read-only check shouldn't
    # download a manager version or pin one in the current project.
    env = {
        **os.environ,
        "COREPACK_ENABLE_NETWORK": "0",
        "COREPACK_ENABLE_AUTO_PIN": "0",
        "npm_config_manage_package_manager_versions": "false",
    }
    try:
        result = subprocess.run(
            [executable, *flags], capture_output=True, text=True, timeout=3, check=False, env=env
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    if result.returncode != 0:
        return None

    lines = result.stdout.strip().splitlines()
    if len(lines) != 1:
        return None
    folder = lines[0].strip().strip('"')
    # A drive by itself (C:) or a root-relative path isn't sufficient.
    if not ntpath.splitdrive(folder)[0] or not ntpath.isabs(folder):
        return None
    return folder


class JSGlobalsCheck(BaseCheck):
    id = "js-globals"
    name = "JS Global Executables"
    category = "toolchain"
    description = "Check whether npm, pnpm and Yarn Classic global executables are on Windows PATH."
    order = 36

    def run(self) -> CheckResult:
        def result(
            status: Status, summary: str, details: list[str] | None = None, hint: str | None = None
        ) -> CheckResult:
            return CheckResult(self.id, self.name, self.category, status, summary, details or [], hint)

        if sys.platform != "win32":
            return result(Status.INFO, "Skipped (Windows-only)")

        # Windows PATH text is always semicolon-separated, even when this code runs on POSIX CI.
        paths = split_path_entries(os.environ.get("PATH", ""), ";")
        path_keys = {_path_key(entry) for entry in paths}
        known: list[str] = []
        missing: list[str] = []
        unavailable: list[str] = []
        for manager, *flags in _COMMANDS:
            executable = shutil.which(manager)
            # Older Python versions may search the current directory as well.
            # Don't run a local shim unless its directory actually appears on PATH.
            if not executable or _path_key(ntpath.dirname(executable)) not in path_keys:
                continue
            folder = _global_bin(executable, tuple(flags))
            if folder is None:
                unavailable.append(f"{manager}: global directory unavailable or unsupported")
                continue

            # Windows npm places executables directly in its global prefix.
            if _path_key(folder) in path_keys:
                known.append(f"{manager}: {folder} (on PATH)")
            else:
                missing.append(f"{manager}: {folder} (missing from PATH)")

        if missing:
            return result(
                Status.WARN,
                f"{len(missing)} JS package manager(s) have a global folder missing from PATH",
                missing + known + unavailable,
                "Add the listed missing folder(s) to your Windows user PATH and restart the terminal.",
            )
        if known:
            return result(Status.OK, "Detected JS global executable folders are on PATH", known + unavailable)
        return result(Status.INFO, "No JS global executable folders could be checked", unavailable)
