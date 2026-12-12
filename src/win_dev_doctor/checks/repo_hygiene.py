"""Check whether .env files in the current Git repository are tracked by Git."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_ENV_FILES = (".env", ".env.local")


def _git(*args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None


class RepoHygieneCheck(BaseCheck):
    id = "repo-hygiene"
    name = "Repo .env Hygiene"
    category = "security"
    description = "Warn when .env or .env.local in the current Git repository is tracked by Git."
    order = 96

    def run(self) -> CheckResult:
        if not shutil.which("git"):
            return CheckResult(self.id, self.name, self.category, Status.INFO, "git is not in PATH (skipped)")

        inside = _git("rev-parse", "--is-inside-work-tree")
        if inside is None or inside.returncode != 0 or inside.stdout.strip() != "true":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Current directory is not inside a Git work tree (skipped)",
            )

        listed = _git("ls-files", "-z", "--", *_ENV_FILES)
        if listed is None or listed.returncode != 0:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Could not list tracked files with git (skipped)",
            )

        # Only Git's index and file existence are inspected; file contents are never read.
        tracked = [name for name in _ENV_FILES if name in listed.stdout.split("\0")]
        if tracked:
            files = " ".join(tracked)
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"Secret env file tracked by Git: {', '.join(tracked)}",
                fix_hint=(
                    f"Untrack with `git rm --cached {files}`, add {files} to .gitignore, "
                    "and rotate any secrets that were committed."
                ),
            )

        present = [name for name in _ENV_FILES if Path(name).exists()]
        if present:
            summary = f"{', '.join(present)} present but not tracked by Git"
        else:
            summary = "No .env or .env.local tracked by Git"
        return CheckResult(self.id, self.name, self.category, Status.OK, summary)
