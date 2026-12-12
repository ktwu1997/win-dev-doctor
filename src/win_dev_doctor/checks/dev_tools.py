"""Detect common Windows developer toolchain binaries and versions."""

from __future__ import annotations

import re
import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status

TOOL_SPECS: tuple[tuple[str, list[str]], ...] = (
    ("git", ["git", "--version"]),
    ("python", ["python", "--version"]),
    ("uv", ["uv", "--version"]),
    ("node", ["node", "--version"]),
    ("npm", ["npm", "--version"]),
    ("rustc", ["rustc", "--version"]),
    ("go", ["go", "version"]),
    ("docker", ["docker", "--version"]),
    ("winget", ["winget", "--version"]),
    ("pwsh", ["pwsh", "--version"]),
)
_TOOL_VERSION = re.compile(r"(?<![\w.])(?:[vV]|go)?(\d+(?:\.\d+)+)")


def _probe_tool(binary: str, cmd: list[str]) -> str | None:
    resolved = shutil.which(binary)
    if not resolved:
        return None
    # Ignore the Microsoft Store redirect stub for python
    if binary == "python" and "windowsapps" in resolved.lower():
        return None
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        output = (proc.stdout or proc.stderr or "").strip()
        if proc.returncode == 0 and output:
            return output.splitlines()[0].strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return None


class DevToolsCheck(BaseCheck):
    id = "tools"
    name = "Developer Toolchain"
    category = "toolchain"
    description = "Detect installed CLI tools (git, python, uv, node, rustc, go, docker, winget)."
    order = 30
    expected_versions: dict[str, str] | None = None

    def run(self) -> CheckResult:
        found: list[str] = []
        missing_core: list[str] = []
        mismatches: list[str] = []
        core_tools = {"git", "python", "uv", "node"}

        for name, cmd in TOOL_SPECS:
            version = _probe_tool(name, cmd)
            expected = (self.expected_versions or {}).get(name)
            if version:
                found.append(f"{name}: {version}")
            elif name in core_tools:
                missing_core.append(name)
            if expected:
                match = _TOOL_VERSION.search(version or "")
                actual = match.group(1) if match else ""
                if not (actual == expected or actual.startswith(f"{expected}.")):
                    mismatches.append(f"{name}: expected {expected}, found {actual or 'no version'}")

        if not found:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.FAIL,
                summary="No standard developer tools found in PATH",
                fix_hint="Install tools via `winget install Git.Git astral-sh.uv OpenJS.NodeJS.LTS`.",
            )

        status = Status.OK if not missing_core else Status.INFO
        summary = f"{len(found)}/{len(TOOL_SPECS)} tools detected"
        if missing_core:
            summary += f" (not in PATH: {', '.join(missing_core)})"
        if mismatches:
            status = Status.WARN
            summary += f". Version expectations unmet: {len(mismatches)}"

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=status,
            summary=summary,
            details=found + mismatches,
        )
