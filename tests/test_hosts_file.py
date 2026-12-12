"""Tests for hosts file and localhost resolution check."""

from __future__ import annotations

import socket
from pathlib import Path

from win_dev_doctor.checks import hosts_file
from win_dev_doctor.checks.hosts_file import (
    HostsFileCheck,
    find_malformed_hosts_lines,
    find_suspicious_hosts_entries,
    parse_hosts_entries,
)
from win_dev_doctor.models import Status


def test_parse_hosts_entries_ignores_comments_and_blank_lines() -> None:
    content = """
    # Comment line
    127.0.0.1 localhost # inline comment
    ::1       localhost

    10.0.0.2  api.local web.local
    """
    assert parse_hosts_entries(content) == [
        ("127.0.0.1", ["localhost"]),
        ("::1", ["localhost"]),
        ("10.0.0.2", ["api.local", "web.local"]),
    ]


def test_dual_stack_localhost_is_not_flagged_as_duplicate() -> None:
    entries = parse_hosts_entries("127.0.0.1 localhost\n::1 localhost\n")
    bad_localhost, duplicates = find_suspicious_hosts_entries(entries)
    assert bad_localhost == []
    assert duplicates == {}


def test_detects_duplicate_and_non_loopback_localhost_entries() -> None:
    entries = parse_hosts_entries(
        "192.168.1.50 localhost\n"
        "127.0.0.1 dev.local\n"
        "10.0.0.8 dev.local\n"
    )
    bad_localhost, duplicates = find_suspicious_hosts_entries(entries)
    assert bad_localhost == [("localhost", "192.168.1.50")]
    assert duplicates == {"dev.local": ["127.0.0.1", "10.0.0.8"]}


def test_check_passes_with_clean_hosts_and_loopback_resolution(monkeypatch, tmp_path: Path) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n::1 localhost\n", encoding="utf-8")
    monkeypatch.setattr(hosts_file, "default_hosts_path", lambda: hosts)
    monkeypatch.setattr(hosts_file, "resolve_localhost", lambda: ["127.0.0.1", "::1"])

    result = HostsFileCheck().run()
    assert result.status == Status.OK
    assert "127.0.0.1" in result.summary
    assert result.fix_hint is None


def test_check_warns_on_duplicate_hosts_entries(monkeypatch, tmp_path: Path) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 myapi.local\n10.0.0.2 myapi.local\n", encoding="utf-8")
    monkeypatch.setattr(hosts_file, "default_hosts_path", lambda: hosts)
    monkeypatch.setattr(hosts_file, "resolve_localhost", lambda: ["127.0.0.1"])

    result = HostsFileCheck().run()
    assert result.status == Status.WARN
    assert "Duplicate" in result.summary
    assert any("myapi.local" in detail for detail in result.details)
    assert result.fix_hint is not None


def test_check_fails_when_localhost_resolution_fails(monkeypatch, tmp_path: Path) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n", encoding="utf-8")
    monkeypatch.setattr(hosts_file, "default_hosts_path", lambda: hosts)

    def _fail() -> list[str]:
        raise socket.gaierror("name resolution failed")

    monkeypatch.setattr(hosts_file, "resolve_localhost", _fail)

    result = HostsFileCheck().run()
    assert result.status == Status.FAIL
    assert "resolution issue" in result.summary
    assert result.fix_hint is not None


def test_check_fails_when_localhost_resolves_to_non_loopback(monkeypatch, tmp_path: Path) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text("203.0.113.5 localhost\n", encoding="utf-8")
    monkeypatch.setattr(hosts_file, "default_hosts_path", lambda: hosts)
    monkeypatch.setattr(hosts_file, "resolve_localhost", lambda: ["203.0.113.5"])

    result = HostsFileCheck().run()
    assert result.status == Status.FAIL
    assert any("203.0.113.5" in detail for detail in result.details)


def test_find_malformed_hosts_lines_reports_line_numbers_and_text() -> None:
    content = (
        "# Comment line\n"
        "\n"
        "127.0.0.1 localhost # inline comment\n"
        "::1 localhost\n"
        "fe80::1%eth0 router.local\n"
        "10.0.0.5\n"
        "999.1.1.1 foo.local\n"
        "not-an-ip bar.local\n"
        "10.0.0.6 # hostname commented out\n"
    )
    assert find_malformed_hosts_lines(content) == [
        (6, "10.0.0.5"),
        (7, "999.1.1.1 foo.local"),
        (8, "not-an-ip bar.local"),
        (9, "10.0.0.6"),
    ]


def test_find_malformed_hosts_lines_accepts_clean_file() -> None:
    content = "# header\n127.0.0.1 localhost\n::1 localhost ip6-localhost\n\n10.0.0.2 api.local\n"
    assert find_malformed_hosts_lines(content) == []


def test_check_warns_on_malformed_hosts_lines(monkeypatch, tmp_path: Path) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n10.0.0.5\n999.1.1.1 foo.local\n", encoding="utf-8")
    monkeypatch.setattr(hosts_file, "default_hosts_path", lambda: hosts)
    monkeypatch.setattr(hosts_file, "resolve_localhost", lambda: ["127.0.0.1"])

    result = HostsFileCheck().run()
    assert result.status == Status.WARN
    assert "Malformed" in result.summary
    assert "Malformed hosts entry at line 2: 10.0.0.5" in result.details
    assert "Malformed hosts entry at line 3: 999.1.1.1 foo.local" in result.details
    assert result.fix_hint is not None
    assert "malformed" in result.fix_hint


def test_check_caps_malformed_hosts_line_details(monkeypatch, tmp_path: Path) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text(
        "127.0.0.1 localhost\n" + "".join(f"bad-{i} host{i}.local\n" for i in range(8)),
        encoding="utf-8",
    )
    monkeypatch.setattr(hosts_file, "default_hosts_path", lambda: hosts)
    monkeypatch.setattr(hosts_file, "resolve_localhost", lambda: ["127.0.0.1"])

    result = HostsFileCheck().run()
    assert result.status == Status.WARN
    malformed = [d for d in result.details if d.startswith("Malformed hosts entry")]
    assert len(malformed) == 5
    assert "... and 3 more malformed hosts line(s)" in result.details


def test_check_keeps_fail_status_when_malformed_lines_also_present(monkeypatch, tmp_path: Path) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text("203.0.113.5 localhost\n10.0.0.5\n", encoding="utf-8")
    monkeypatch.setattr(hosts_file, "default_hosts_path", lambda: hosts)
    monkeypatch.setattr(hosts_file, "resolve_localhost", lambda: ["203.0.113.5"])

    result = HostsFileCheck().run()
    assert result.status == Status.FAIL
    assert "Malformed hosts entry at line 2: 10.0.0.5" in result.details


def test_check_ok_for_valid_hosts_with_utf8_bom_and_ipv6_zone(monkeypatch, tmp_path: Path) -> None:
    hosts = tmp_path / "hosts"
    hosts.write_text(
        "127.0.0.1 localhost\n::1 localhost\nfe80::1%eth0 router.local\n",
        encoding="utf-8-sig",
    )
    monkeypatch.setattr(hosts_file, "default_hosts_path", lambda: hosts)
    monkeypatch.setattr(hosts_file, "resolve_localhost", lambda: ["127.0.0.1", "::1"])

    result = HostsFileCheck().run()
    assert result.status == Status.OK
    assert result.fix_hint is None
