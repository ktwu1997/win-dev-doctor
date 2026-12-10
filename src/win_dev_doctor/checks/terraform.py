"""Check that the Terraform or OpenTofu CLI is on PATH."""

from __future__ import annotations

import os
import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_CLIS = ("terraform", "tofu")


def _cli_version(path: str) -> str | None:
    try:
        proc = subprocess.run(
            [path, "-version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            # Skip Terraform's online update check.
            env={**os.environ, "CHECKPOINT_DISABLE": "1"},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    output = (proc.stdout or proc.stderr).strip()
    return output.splitlines()[0] if output else None


class TerraformCheck(BaseCheck):
    id = "terraform"
    name = "Terraform / OpenTofu"
    category = "toolchain"
    description = "Check whether terraform or tofu is on PATH and report their versions."
    order = 66

    def run(self) -> CheckResult:
        found = {cli: path for cli in _CLIS if (path := shutil.which(cli))}

        if not found:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="terraform and tofu are not installed or not on PATH (skipped)",
                fix_hint=(
                    "Install Terraform with `winget install Hashicorp.Terraform` or OpenTofu "
                    "with `winget install OpenTofu.Tofu` if you manage infrastructure as code."
                ),
            )

        versions = {cli: _cli_version(path) for cli, path in found.items()}
        unreadable = [cli for cli, version in versions.items() if version is None]
        details = ", ".join(f"{cli} ({version})" if version else cli for cli, version in versions.items())

        if unreadable:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.WARN,
                summary=f"Found {details} but the version of {', '.join(unreadable)} could not be read",
                fix_hint="Run the tool with `-version` in a terminal to see the error, or reinstall it.",
            )

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"Infrastructure-as-code CLI installed ({details})",
        )
