"""Check that eza or exa is available on PATH."""

from __future__ import annotations

import re
import shutil
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status

VERSION_LINE = re.compile(r"^v?\d+\.\d+\.\d+(?:\S+)?$")


class EzaCheck(BaseCheck):
    id = "eza"
    name = "eza / exa"
    category = "toolchain"
    description = "Check whether eza or its predecessor exa is on PATH."
    order = 52

    def run(self) -> CheckResult:
        tool = "eza"
        executable = shutil.which(tool)
        if not executable:
            tool = "exa"
            executable = shutil.which(tool)
        if not executable:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "Neither eza nor exa is on PATH (skipped)",
            )

        try:
            proc = subprocess.run(
                [executable, "--version"],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=3,
                check=False,
            )
            if proc.returncode == 0:
                for line in (proc.stdout.strip() or proc.stderr.strip()).splitlines():
                    first_word = line.strip().split(maxsplit=1)
                    if first_word and VERSION_LINE.fullmatch(first_word[0]):
                        return CheckResult(
                            self.id,
                            self.name,
                            self.category,
                            Status.OK,
                            f"{tool} is installed ({first_word[0]})",
                        )
        except (OSError, subprocess.SubprocessError):
            pass
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.WARN,
            f"{tool} is on PATH but its version output could not be read",
            fix_hint=f"Run `{tool} --version` in a terminal to see the error.",
        )
