"""Check Windows-critical Git configuration settings."""

from __future__ import annotations

import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status
from win_dev_doctor.user_paths import git_environment


def _git_config_get(key: str, type_: str | None = None) -> str | None:
    args = ["git", "config", "--global"]
    if type_:
        args.append(f"--type={type_}")
    try:
        proc = subprocess.run(
            [*args, "--get", key],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
            env=git_environment(),
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return None


class GitConfigCheck(BaseCheck):
    id = "git"
    name = "Git Windows Config"
    category = "toolchain"
    description = "Verify Git identity, core.longpaths, and line-ending (core.autocrlf) settings."
    order = 40

    def run(self) -> CheckResult:
        if not shutil.which("git"):
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="git is not in PATH (skipped)",
                fix_hint="Install Git via `winget install Git.Git`.",
            )

        warnings: list[str] = []
        hints: list[str] = []

        user_name = _git_config_get("user.name")
        user_email = _git_config_get("user.email")
        longpaths = _git_config_get("core.longpaths")
        autocrlf = _git_config_get("core.autocrlf")

        if not user_name or not user_email:
            warnings.append("Global git user.name or user.email is not set")
            hints.append(
                'git config --global user.name "Your Name" '
                '&& git config --global user.email "you@example.com"'
            )

        if (longpaths or "").lower() != "true":
            warnings.append(f"core.longpaths is `{longpaths or 'unset'}` (recommended: true on Windows)")
            hints.append("git config --global core.longpaths true")

        if autocrlf is None:
            warnings.append("core.autocrlf is unset (can cause CRLF/LF diff noise across Windows/Linux)")
            hints.append("git config --global core.autocrlf true")

        if not warnings:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.OK,
                summary=f"Git configured for Windows ({user_name}, autocrlf={autocrlf}, longpaths=true)",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.WARN,
            summary=f"{len(warnings)} Git Windows setting(s) need attention",
            details=warnings,
            fix_hint=" ; ".join(hints),
        )
