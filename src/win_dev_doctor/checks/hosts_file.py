"""Check localhost DNS resolution and detect suspicious, duplicate or malformed hosts file entries."""

from __future__ import annotations

import ipaddress
import os
import socket
import sys
from collections import defaultdict
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status

_LOOPBACK_HOSTS = frozenset({"localhost"})
_MAX_MALFORMED_DETAILS = 5


def default_hosts_path() -> Path:
    """Return the platform's default hosts file path."""
    if sys.platform == "win32":
        system_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        return Path(system_root) / "System32" / "drivers" / "etc" / "hosts"
    return Path("/etc/hosts")


def parse_hosts_entries(content: str) -> list[tuple[str, list[str]]]:
    """Parse active `(ip, [hostnames...])` lines from a hosts file."""
    entries: list[tuple[str, list[str]]] = []
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        ip = parts[0]
        hosts = [host.lower() for host in parts[1:]]
        entries.append((ip, hosts))
    return entries


def find_malformed_hosts_lines(content: str) -> list[tuple[int, str]]:
    """Return `(line_number, text)` for active lines without a hostname or with an invalid IP."""
    malformed: list[tuple[int, str]] = []
    for line_number, raw_line in enumerate(content.splitlines(), start=1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2 or _ip_family(parts[0]) is None:
            malformed.append((line_number, line))
    return malformed


def _ip_family(ip: str) -> int | None:
    try:
        return ipaddress.ip_address(ip).version
    except ValueError:
        return None


def _is_loopback_ip(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def find_suspicious_hosts_entries(
    entries: list[tuple[str, list[str]]],
) -> tuple[list[tuple[str, str]], dict[str, list[str]]]:
    """Return `(non_loopback_localhost_entries, duplicate_host_mappings)`."""
    non_loopback_localhost: list[tuple[str, str]] = []
    # Track per-(host, ip_version) so dual-stack IPv4+IPv6 localhost entries are allowed.
    seen_by_family: dict[tuple[str, int | None], list[str]] = defaultdict(list)

    for ip, hosts in entries:
        family = _ip_family(ip)
        for host in hosts:
            if host in _LOOPBACK_HOSTS and not _is_loopback_ip(ip):
                non_loopback_localhost.append((host, ip))
            seen_by_family[(host, family)].append(ip)

    duplicates: dict[str, list[str]] = {}
    for (host, _family), ips in seen_by_family.items():
        if len(ips) > 1:
            duplicates.setdefault(host, []).extend(ips)

    return non_loopback_localhost, duplicates


def resolve_localhost() -> list[str]:
    """Resolve `localhost` via the OS resolver and return unique IP strings."""
    infos = socket.getaddrinfo("localhost", None, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ip = str(sockaddr[0]).split("%", 1)[0]
            if ip not in ips:
                ips.append(ip)
    return ips


class HostsFileCheck(BaseCheck):
    id = "hosts-file"
    name = "Hosts File & Localhost"
    category = "runtime"
    description = (
        "Verify localhost resolution and check the hosts file for duplicate, malformed or suspicious entries."
    )
    order = 62

    def run(self) -> CheckResult:
        details: list[str] = []
        status = Status.OK
        fix_hints: list[str] = []

        resolved_ips: list[str] = []
        resolve_error: str | None = None
        try:
            resolved_ips = resolve_localhost()
        except OSError as exc:
            resolve_error = str(exc)

        if resolve_error is not None or not resolved_ips:
            status = Status.FAIL
            msg = f"localhost failed to resolve ({resolve_error or 'no addresses returned'})"
            details.append(msg)
            fix_hints.append("Ensure localhost maps to 127.0.0.1 / ::1 or DNS loopback resolution works.")
        else:
            non_loopback = [ip for ip in resolved_ips if not _is_loopback_ip(ip)]
            if non_loopback:
                status = Status.FAIL
                details.append(
                    f"localhost resolved to non-loopback address(es): {', '.join(non_loopback)}"
                )
                fix_hints.append("Remove non-loopback localhost overrides from the hosts file.")
            else:
                details.append(f"localhost resolved cleanly to {', '.join(resolved_ips)}")

        duplicates: dict[str, list[str]] = {}
        malformed: list[tuple[int, str]] = []
        hosts_path = default_hosts_path()
        try:
            content = hosts_path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            details.append(f"Could not read {hosts_path}: {exc}")
            if status == Status.OK:
                status = Status.INFO
        else:
            entries = parse_hosts_entries(content)
            bad_localhost, duplicates = find_suspicious_hosts_entries(entries)
            if bad_localhost:
                status = Status.FAIL
                for host, ip in bad_localhost:
                    details.append(f"Suspicious hosts entry: {host} -> {ip} (expected loopback)")
                fix_hints.append(
                    f"Edit {hosts_path} (as Administrator) to remove non-loopback localhost rows."
                )
            if duplicates:
                if status == Status.OK:
                    status = Status.WARN
                for host, ips in sorted(duplicates.items()):
                    details.append(f"Duplicate hosts entry for '{host}': {', '.join(ips)}")
                fix_hints.append(f"Deduplicate repeated hostnames in {hosts_path}.")
            malformed = find_malformed_hosts_lines(content)
            if malformed:
                if status == Status.OK:
                    status = Status.WARN
                for line_number, text in malformed[:_MAX_MALFORMED_DETAILS]:
                    details.append(f"Malformed hosts entry at line {line_number}: {text}")
                if len(malformed) > _MAX_MALFORMED_DETAILS:
                    details.append(
                        f"... and {len(malformed) - _MAX_MALFORMED_DETAILS} more malformed hosts line(s)"
                    )
                fix_hints.append(
                    f"Fix or comment out malformed lines in {hosts_path} (expected '<IP> <hostname> ...')."
                )

        if status == Status.FAIL:
            summary = "localhost resolution issue detected"
        elif status == Status.WARN:
            if duplicates and malformed:
                summary = "Duplicate and malformed hosts file entries detected"
            elif malformed:
                summary = "Malformed hosts file entries detected"
            else:
                summary = "Duplicate hosts file entries detected"
        elif status == Status.INFO:
            summary = "localhost resolves cleanly (hosts file unreadable)"
        else:
            summary = f"localhost resolves cleanly ({', '.join(resolved_ips)})"

        return CheckResult(
            check_id=self.id,
            name=self.name,
            category=self.category,
            status=status,
            summary=summary,
            details=details,
            fix_hint=" ".join(dict.fromkeys(fix_hints)) or None,
        )
