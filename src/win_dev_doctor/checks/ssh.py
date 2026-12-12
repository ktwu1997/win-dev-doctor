"""Report default SSH keys in ~/.ssh and whether ssh-agent is reachable."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_KEY_NAMES = ("id_ed25519", "id_rsa")

# `ssh-add -l` exit codes: 0 = identities listed, 1 = agent has none, 2 = cannot connect.
_AGENT_STATES = {
    0: (Status.OK, "ssh-agent is reachable and has identities loaded"),
    1: (Status.INFO, "ssh-agent is reachable but has no identities loaded"),
    2: (Status.WARN, "ssh-agent is not reachable"),
}


def _ssh_dir() -> Path:
    return Path.home() / ".ssh"


def _agent_exit_code(executable: str) -> int | None:
    """Return the exit code of `ssh-add -l`, discarding its output."""
    try:
        proc = subprocess.run(
            [executable, "-l"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.returncode


def _agent_hint() -> str:
    if os.name == "nt":
        return (
            "Start the Windows OpenSSH agent: `Set-Service ssh-agent -StartupType Automatic; "
            "Start-Service ssh-agent` (elevated PowerShell)."
        )
    return 'Start an agent with `eval "$(ssh-agent -s)"` so SSH_AUTH_SOCK is set.'


class SshCheck(BaseCheck):
    id = "ssh"
    name = "SSH Keys & Agent"
    category = "toolchain"
    description = "Check for default SSH keys in ~/.ssh and whether ssh-agent is reachable."
    order = 41

    def run(self) -> CheckResult:
        ssh_add = shutil.which("ssh-add")
        if not ssh_add:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.INFO,
                "OpenSSH client (ssh-add) is not on PATH (skipped)",
                fix_hint="Install the OpenSSH Client (Windows optional feature) or another OpenSSH build.",
            )

        # Only file existence is checked; private key contents are never opened.
        directory = _ssh_dir()
        keys = [name for name in _KEY_NAMES if (directory / name).is_file()]
        status, agent = _AGENT_STATES.get(
            _agent_exit_code(ssh_add), (Status.WARN, "ssh-agent status could not be read")
        )

        if not keys:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "No SSH key found in ~/.ssh (id_ed25519 / id_rsa)",
                [agent],
                fix_hint="Create one with `ssh-keygen -t ed25519`.",
            )

        summary = f"SSH key found ({', '.join(keys)}); {agent}"
        if status is Status.OK:
            return CheckResult(self.id, self.name, self.category, status, summary)
        fix_hint = (
            f"Load your key with `ssh-add ~/.ssh/{keys[0]}`." if status is Status.INFO else _agent_hint()
        )
        return CheckResult(self.id, self.name, self.category, status, summary, fix_hint=fix_hint)
