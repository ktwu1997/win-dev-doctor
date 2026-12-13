"""Run a short-lived command with a hard wall-clock bound.

`subprocess.run(timeout=...)` only kills the process it started. Windows CLIs such as
`docker` spawn helper processes that inherit the stdout pipe, so the timeout fires but
`run()` keeps reading until the grandchildren exit — a 3 s budget turns into 20 s on a
stopped Docker Desktop. This helper kills the whole process tree on timeout.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
from dataclasses import dataclass

KILL_GRACE_SECONDS = 2.0


@dataclass(frozen=True, slots=True)
class BoundedResult:
    stdout: str
    stderr: str
    returncode: int | None
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return not self.timed_out and self.returncode == 0


def _kill_tree(proc: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5,
                check=False,
            )
    else:
        with contextlib.suppress(OSError, ProcessLookupError, PermissionError):
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    with contextlib.suppress(OSError):
        proc.kill()


def run_bounded(
    cmd: list[str],
    *,
    timeout: float,
    encoding: str = "utf-8",
) -> BoundedResult:
    """Run `cmd`, never exceed roughly `timeout` + KILL_GRACE_SECONDS, and never raise."""
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding=encoding,
            errors="replace",
            start_new_session=os.name != "nt",
        )
    except (OSError, ValueError):
        return BoundedResult("", "", None, timed_out=False)

    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        with contextlib.suppress(subprocess.TimeoutExpired, OSError, ValueError):
            proc.communicate(timeout=KILL_GRACE_SECONDS)
        return BoundedResult("", "", None, timed_out=True)
    return BoundedResult(stdout or "", stderr or "", proc.returncode, timed_out=False)
