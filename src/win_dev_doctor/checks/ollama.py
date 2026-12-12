"""Check Ollama CLI availability and whether its local API port (11434) is listening."""

from __future__ import annotations

import shutil
import socket
import subprocess

from win_dev_doctor.models import BaseCheck, CheckResult, Status


def _is_port_listening(port: int = 11434) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return True
    except OSError:
        return False


class OllamaCheck(BaseCheck):
    id = "ollama"
    name = "Ollama Local AI"
    category = "ai"
    description = "Check whether Ollama CLI is on PATH and its local API port (11434) is listening."

    def run(self) -> CheckResult:
        exe = shutil.which("ollama")
        if not exe:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.INFO,
                summary="ollama not found on PATH",
                fix_hint="Install Ollama from https://ollama.com if you run local LLMs.",
            )

        version = ""
        try:
            proc = subprocess.run(
                [exe, "--version"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            version = (proc.stdout or proc.stderr or "").strip().splitlines()[0]
        except (OSError, subprocess.SubprocessError, IndexError):
            version = "unknown version"

        listening = _is_port_listening(11434)
        port_note = "API listening on :11434" if listening else "API not listening on :11434"
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.OK,
            summary=f"{version} ({port_note})",
            details={"executable": exe, "port_11434": listening},
        )
