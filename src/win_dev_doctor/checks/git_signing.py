"""Report whether Git signs commits by default, and with which format."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.git_config import _git_config_get
from win_dev_doctor.models import BaseCheck, CheckResult, Status


class GitSigningCheck(BaseCheck):
    id = "git-signing"
    name = "Git Commit Signing"
    category = "toolchain"
    description = "Report the global commit.gpgsign and gpg.format settings."
    order = 40

    def run(self) -> CheckResult:
        if not shutil.which("git"):
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Git is not on PATH (skipped)")

        # --type=bool normalizes every value Git treats as a boolean (yes/on/1,
        # a bare key) to true/false; an invalid value falls back to the raw text.
        gpgsign = _git_config_get("commit.gpgsign", type_="bool") or _git_config_get("commit.gpgsign")
        gpg_format = _git_config_get("gpg.format") or "openpgp"
        if gpgsign == "true":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.OK,
                f"commit.gpgsign=true, gpg.format={gpg_format}",
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.INFO,
            f"commit.gpgsign={gpgsign or '(not set)'}; commits are not signed by default",
            fix_hint="git config --global commit.gpgsign true "
            "(set gpg.format ssh and user.signingkey to sign with an SSH key)",
        )
