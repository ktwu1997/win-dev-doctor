"""Detect protoc, buf, and grpcurl on PATH and conflicting protoc copies."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

# grpcurl takes a single-dash version flag.
TOOLS: tuple[tuple[str, str], ...] = (
    ("protoc", "--version"),
    ("buf", "--version"),
    ("grpcurl", "-version"),
)
# Matches `libprotoc 25.1`, `1.28.1`, and `grpcurl v1.8.9`.
_VERSION = re.compile(r"(?<![\w.])v?(\d+(?:\.\d+)+(?:-[0-9A-Za-z.]+)?)")


def _tool_version(executable: str, flag: str) -> str | None:
    """Return the tool's version number, its first output line, or None if it cannot be read."""
    try:
        proc = subprocess.run(
            [executable, flag],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    # Older grpcurl releases print their version to stderr.
    output = (proc.stdout or "").strip() or (proc.stderr or "").strip()
    if not output:
        return None
    first_line = output.splitlines()[0].strip()
    match = _VERSION.search(first_line)
    return match.group(1) if match else first_line


def _protoc_copies(path_value: str) -> list[str]:
    """Return each distinct protoc executable on PATH, in PATH order."""
    copies: list[str] = []
    seen: set[str] = set()
    for entry in path_value.split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry:
            continue
        for name in ("protoc.exe", "protoc"):
            candidate = Path(entry) / name
            if candidate.is_file():
                key = os.path.normcase(os.path.realpath(candidate))
                if key not in seen:
                    seen.add(key)
                    copies.append(str(candidate))
                break
    return copies


class ProtobufCheck(BaseCheck):
    id = "protobuf"
    name = "Protobuf / gRPC"
    category = "toolchain"
    description = "Detect protoc, buf, and grpcurl on PATH and protoc copies with different versions."
    order = 49

    def run(self) -> CheckResult:
        found: list[str] = []
        unreadable: list[str] = []
        details: list[str] = []
        protoc_on_path = False
        for tool, flag in TOOLS:
            # Run the resolved path so .cmd shims start on Windows.
            executable = shutil.which(tool)
            if not executable:
                details.append(f"{tool}: not on PATH")
                continue
            protoc_on_path = protoc_on_path or tool == "protoc"
            version = _tool_version(executable, flag)
            if version is None:
                unreadable.append(f"`{tool} {flag}`")
                details.append(f"{tool}: version could not be read ({executable})")
            else:
                found.append(f"{tool} {version}")
                details.append(f"{tool}: {version} ({executable})")

        if not found and not unreadable:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="protoc, buf, and grpcurl are not on PATH (not used)",
            )

        if protoc_on_path:
            copies = _protoc_copies(os.environ.get("PATH", ""))
            if len(copies) > 1:
                versions = {copy: _tool_version(copy, "--version") for copy in copies}
                distinct = sorted({version for version in versions.values() if version})
                if len(distinct) > 1:
                    for index, (copy, version) in enumerate(versions.items()):
                        role = "active" if index == 0 else "shadowed"
                        details.append(f"protoc copy ({role}): {copy} -> {version or 'version unreadable'}")
                    return CheckResult(
                        check_id=self.id,
                        name=self.name,
                        category=self.category,
                        status=Status.WARN,
                        summary=(
                            f"{len(copies)} protoc copies on PATH report different versions "
                            f"({', '.join(distinct)})"
                        ),
                        details=details,
                        fix_hint=(
                            "Run `where.exe protoc` to list every copy, then remove the one you do not "
                            "use or move the one you want earlier on PATH."
                        ),
                    )

        if unreadable:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary=f"{', '.join(unreadable)} could not be read",
                details=details,
                fix_hint=f"Run {', '.join(unreadable)} in a terminal to see the error, or reinstall it.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"Found {', '.join(found)}",
            details=details,
        )
