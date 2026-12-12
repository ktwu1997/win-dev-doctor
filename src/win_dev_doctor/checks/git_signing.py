"""Report whether Git signs commits by default, and with which format."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.git_config import _git_config_get
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_SIGNERS = {
    "openpgp": ("gpg.openpgp.program", "gpg"),
    "ssh": ("gpg.ssh.program", "ssh-keygen"),
    "x509": ("gpg.x509.program", "gpgsm"),
}


class GitSigningCheck(BaseCheck):
    id = "git-signing"
    name = "Git Commit Signing"
    category = "toolchain"
    description = "Check global Git signing settings and the configured signing executable."
    order = 40

    def run(self) -> CheckResult:
        if not shutil.which("git"):
            return CheckResult(self.id, self.name, self.category, Status.INFO, "Git is not on PATH (skipped)")

        # --type=bool normalizes every value Git treats as a boolean (yes/on/1,
        # a bare key) to true/false; an invalid value falls back to the raw text.
        gpgsign = _git_config_get("commit.gpgsign", type_="bool") or _git_config_get("commit.gpgsign")
        if gpgsign != "true":
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                f"commit.gpgsign={gpgsign or '(not set)'}; commits are not signed by default",
                fix_hint="git config --global commit.gpgsign true "
                "(set gpg.format ssh and user.signingkey to sign with an SSH key)",
            )

        gpg_format = _git_config_get("gpg.format") or "openpgp"
        if gpg_format not in _SIGNERS:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Configured Git signing format is unrecognized",
                fix_hint="Check `git config --global --get gpg.format`.",
            )

        program_key, default_program = _SIGNERS[gpg_format]
        program = _git_config_get(program_key)
        if not program and gpg_format == "openpgp":
            program = _git_config_get("gpg.program")

        warnings = []
        if not shutil.which(program or default_program):
            warnings.append(f"The {gpg_format} signing program could not be found")
        have_signing_key = bool(_git_config_get("user.signingkey"))
        if not have_signing_key and gpg_format == "ssh":
            have_signing_key = bool(_git_config_get("gpg.ssh.defaultKeyCommand"))
        if not have_signing_key:
            warnings.append("No explicit user.signingkey is configured")

        summary = f"commit.gpgsign=true, gpg.format={gpg_format}"
        if warnings:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                f"{summary}; check signing configuration",
                warnings,
                fix_hint="Verify the configured signing program and select the intended signing key in Git.",
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.OK,
            summary,
        )
