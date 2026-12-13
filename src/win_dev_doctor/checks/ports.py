"""Inspect listening TCP ports and kill stuck dev-server processes cleanly."""

from __future__ import annotations

import os
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from types import SimpleNamespace

import psutil

from win_dev_doctor.models import BaseCheck, CheckResult, Status

COMMON_DEV_PORTS: frozenset[int] = frozenset(
    {
        3000,
        3001,
        4000,
        4200,
        5000,
        5173,
        5174,
        5432,
        6379,
        8000,
        8080,
        8081,
        8888,
        9000,
        27017,
    }
)
_COMMAND_PREVIEW_LIMIT = 120
_SENSITIVE_OPTIONS = {"password", "token", "secret", "api-key", "apikey", "authorization"}


@dataclass(slots=True)
class PortEntry:
    """Represents a listening TCP port and its owning process."""

    port: int
    address: str
    pid: int
    process_name: str
    exe: str
    cmdline: str
    command_preview: str = ""


@dataclass(frozen=True, slots=True)
class NamedProcess:
    pid: int
    name: str
    created: float


def _fold_name(name: str) -> str:
    """Case- and form-insensitive key: `café.exe` typed as NFC or NFD matches the process."""
    return unicodedata.normalize("NFC", name).casefold()


def _exe_key(name: str, *, windows: bool) -> str:
    folded = _fold_name(name)
    return folded.removesuffix(".exe") if windows else folded


def list_named_processes(name: str) -> list[NamedProcess]:
    """Take a snapshot of processes with an exact executable name."""
    windows = sys.platform == "win32"
    wanted = _exe_key(name, windows=windows)
    matches = []
    for process in psutil.process_iter(["name", "create_time"]):
        if process.pid <= 4 or process.pid == os.getpid():
            continue
        info = process.info
        actual, created = info.get("name"), info.get("create_time")
        if not actual or created is None:
            continue
        candidate = _exe_key(actual, windows=windows)
        if candidate == wanted:
            matches.append(NamedProcess(process.pid, actual, created))
    return sorted(matches, key=lambda item: item.pid)


def stop_named_processes(
    matches: list[NamedProcess], *, force: bool = False
) -> tuple[list[NamedProcess], list[str]]:
    """Stop only the process instances shown in the preview."""
    stopped, errors = [], []
    for item in matches:
        if item.pid <= 4 or item.pid == os.getpid():
            errors.append(f"Refused to stop protected PID {item.pid}")
            continue
        try:
            process = psutil.Process(item.pid)
            if process.create_time() != item.created:
                errors.append(f"PID {item.pid} changed since preview")
                continue
            if force:
                process.kill()
            else:
                process.terminate()
            process.wait(timeout=3)
            stopped.append(item)
        except psutil.NoSuchProcess:
            continue
        except (psutil.AccessDenied, psutil.TimeoutExpired, OSError) as exc:
            errors.append(f"PID {item.pid} ({item.name}): {exc}")
    return stopped, errors


def _command_preview(arguments: list[str]) -> str:
    visible = []
    redact_next = False
    for arg in arguments:
        if redact_next:
            visible.append("<redacted>")
            redact_next = False
            continue
        name, separator, _ = arg.partition("=")
        key = name.lstrip("-").casefold().replace("_", "-")
        if key in _SENSITIVE_OPTIONS and separator:
            visible.append(f"{name}{separator}<redacted>")
        else:
            visible.append(arg)
            redact_next = name.startswith("-") and key in _SENSITIVE_OPTIONS
    text = subprocess.list2cmdline(visible)
    return text if len(text) <= _COMMAND_PREVIEW_LIMIT else text[: _COMMAND_PREVIEW_LIMIT - 1] + "…"


def _describe_pid(pid: int) -> tuple[str, str, str, str]:
    if pid <= 0:
        return ("System", "", "", "")
    try:
        proc = psutil.Process(pid)
        name = proc.name()
        try:
            exe = proc.exe()
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
            exe = ""
        try:
            arguments = proc.cmdline()
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError, UnicodeError):
            arguments = []
        return (name, exe, " ".join(arguments), _command_preview(arguments))
    except (psutil.NoSuchProcess, psutil.AccessDenied, OSError, UnicodeError):
        return ("<unknown>", "", "", "")


def _own_process_connections() -> list[SimpleNamespace]:
    """Return current-process sockets when global socket enumeration is denied."""
    try:
        connections = psutil.Process(os.getpid()).net_connections(kind="tcp")
    except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
        return []
    return [
        SimpleNamespace(status=conn.status, laddr=conn.laddr, pid=os.getpid())
        for conn in connections
    ]


def list_listening_ports(
    *,
    dev_only: bool = False,
    port_filter: int | None = None,
    dev_ports: frozenset[int] = COMMON_DEV_PORTS,
) -> list[PortEntry]:
    """Return active TCP LISTEN sockets sorted by port and PID."""
    entries: list[PortEntry] = []
    seen: set[tuple[int, int, str]] = set()

    try:
        connections = psutil.net_connections(kind="tcp")
    except psutil.AccessDenied:
        # macOS and some restricted Windows accounts cannot enumerate all PIDs.
        # At least report sockets owned by the current process instead of nothing.
        connections = _own_process_connections()

    for conn in connections:
        if conn.status != psutil.CONN_LISTEN or not conn.laddr:
            continue
        port = conn.laddr.port
        addr = conn.laddr.ip
        pid = conn.pid or 0

        if port_filter is not None and port != port_filter:
            continue
        if dev_only and port not in dev_ports:
            continue

        key = (port, pid, addr)
        if key in seen:
            continue
        seen.add(key)

        name, exe, cmdline, command_preview = _describe_pid(pid)
        entries.append(
            PortEntry(
                port=port,
                address=addr,
                pid=pid,
                process_name=name,
                exe=exe,
                cmdline=cmdline,
                command_preview=command_preview,
            )
        )

    entries.sort(key=lambda e: (e.port, e.pid, e.address))
    return entries


def kill_port(port: int, *, force: bool = False) -> tuple[list[PortEntry], list[str]]:
    """Terminate all processes listening on `port`.

    Returns `(killed_entries, error_messages)`.
    """
    matches = list_listening_ports(port_filter=port)
    if not matches:
        return ([], [])

    killed: list[PortEntry] = []
    errors: list[str] = []
    handled_pids: set[int] = set()

    for entry in matches:
        if entry.pid in handled_pids:
            continue
        handled_pids.add(entry.pid)

        if entry.pid <= 4:
            errors.append(f"Refused to kill protected system PID {entry.pid} ({entry.process_name})")
            continue

        try:
            proc = psutil.Process(entry.pid)
            if force:
                proc.kill()
            else:
                proc.terminate()
            proc.wait(timeout=3)
            killed.append(entry)
        except psutil.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=2)
                killed.append(entry)
            except (psutil.NoSuchProcess, psutil.AccessDenied, OSError) as exc:
                errors.append(f"PID {entry.pid} ({entry.process_name}): {exc}")
        except psutil.NoSuchProcess:
            killed.append(entry)
        except (psutil.AccessDenied, OSError) as exc:
            errors.append(f"PID {entry.pid} ({entry.process_name}): {exc}")

    return (killed, errors)


class DevPortsCheck(BaseCheck):
    id = "ports"
    name = "Active Dev Ports"
    category = "runtime"
    description = "List processes bound to common local development ports (3000, 5173, 8000, 8080, etc.)."
    order = 60
    monitored_ports: frozenset[int] | None = None

    def run(self) -> CheckResult:
        options = {"dev_ports": self.monitored_ports} if self.monitored_ports is not None else {}
        dev_ports = list_listening_ports(dev_only=True, **options)
        if not dev_ports:
            return CheckResult(
                check_id=self.id,
                name=self.name,
                category=self.category,
                status=Status.OK,
                summary="No common dev ports currently occupied",
            )

        details = [f":{p.port} -> {p.process_name} (PID {p.pid})" for p in dev_ports]
        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=Status.INFO,
            summary=f"{len(dev_ports)} dev port(s) listening",
            details=details,
            fix_hint="Run `wdd ports` to inspect or `wdd kill <port>` to free a stuck port.",
        )
