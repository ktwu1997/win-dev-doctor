"""Report default SSH keys in ~/.ssh, ssh-agent reachability and the Windows ssh-agent service."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status
from win_dev_doctor.user_paths import find_user_path

_KEY_NAMES = ("id_ed25519", "id_rsa")

# `ssh-add -l` exit codes: 0 = identities listed, 1 = agent has none, 2 = cannot connect.
_AGENT_STATES = {
    0: (Status.OK, "ssh-agent is reachable and has identities loaded"),
    1: (Status.INFO, "ssh-agent is reachable but has no identities loaded"),
    2: (Status.WARN, "ssh-agent is not reachable"),
}

_SERVICE_QUERY = "$s = Get-Service ssh-agent -ErrorAction Stop; $s.StartType.ToString(); $s.Status.ToString()"
_SERVICE_HINT = (
    "Enable and start the Windows OpenSSH agent from an elevated PowerShell: "
    "`Get-Service ssh-agent | Set-Service -StartupType Automatic; Start-Service ssh-agent`."
)


def _ssh_dir() -> Path:
    """Find ~/.ssh even when the profile or Documents folder is redirected."""
    return find_user_path(".ssh")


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


def _agent_service() -> tuple[str, str] | None:
    """Return the Windows ssh-agent service (StartType, Status), or None when it cannot be read."""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SERVICE_QUERY],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    return (lines[0], lines[1]) if len(lines) == 2 else None


def _service_diagnosis() -> tuple[str, str] | None:
    """Explain an unreachable agent from the Windows ssh-agent service: (note, fix hint)."""
    service = _agent_service()
    if service is None:
        return None
    start_type, state = service
    if start_type == "Disabled":
        return "Windows ssh-agent service is disabled", _SERVICE_HINT
    if state != "Running":
        return f"Windows ssh-agent service is not running (startup type {start_type})", _SERVICE_HINT
    return (
        "Windows ssh-agent service is running",
        "Check that `ssh-add` on PATH is the Windows OpenSSH one (`where.exe ssh-add`) "
        "and that SSH_AUTH_SOCK does not point to another agent.",
    )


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
    description = (
        "Check for default SSH keys in ~/.ssh, whether ssh-agent is reachable and, on Windows, "
        "whether the ssh-agent service is enabled and running."
    )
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
        # The Windows service is Disabled by default, so explain an unreachable agent from its state.
        service = _service_diagnosis() if status is Status.WARN and os.name == "nt" else None

        if not keys:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "No SSH key found in ~/.ssh (id_ed25519 / id_rsa)",
                [agent, service[0]] if service else [agent],
                fix_hint="Create one with `ssh-keygen -t ed25519`." + (f" {service[1]}" if service else ""),
            )

        summary = f"SSH key found ({', '.join(keys)}); {agent}"
        if status is Status.OK:
            return CheckResult(self.id, self.name, self.category, status, summary)
        if service:
            summary = f"{summary}; {service[0]}"
        if status is Status.INFO:
            fix_hint = f"Load your key with `ssh-add ~/.ssh/{keys[0]}`."
        else:
            fix_hint = service[1] if service else _agent_hint()
        return CheckResult(self.id, self.name, self.category, status, summary, fix_hint=fix_hint)
