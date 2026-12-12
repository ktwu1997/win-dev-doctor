"""Exercise Windows diagnostic subprocess output with localized fixtures."""

from __future__ import annotations

import codecs
import subprocess

import pytest

from win_dev_doctor.checks import defender, excluded_ports, wsl
from win_dev_doctor.command_output import decode_command_output


@pytest.mark.parametrize(
    "raw",
    [
        "开发環境\r\nUbuntu-日本\r\n".encode("utf-8-sig"),
        "开发環境\r\nUbuntu-日本\r\n".encode("utf-16-le"),
        codecs.BOM_UTF16_BE + "开发環境\r\nUbuntu-日本\r\n".encode("utf-16-be"),
    ],
)
def test_wsl_preserves_localized_distro_names(monkeypatch, raw) -> None:
    monkeypatch.setattr(wsl.shutil, "which", lambda binary: "wsl.exe")
    monkeypatch.setattr(
        wsl.subprocess, "run", lambda args, **options: subprocess.CompletedProcess(args, 0, raw, b"")
    )
    assert wsl.list_wsl_distros() == ["开发環境", "Ubuntu-日本"]


def test_localized_netsh_keeps_numeric_rows(monkeypatch) -> None:
    raw = "Portbereiche für TCP\r\n   3000  3002   *\r\n".encode("cp850")
    monkeypatch.setattr(excluded_ports.shutil, "which", lambda binary: "netsh.exe")
    monkeypatch.setattr(
        excluded_ports.subprocess,
        "run",
        lambda args, **options: subprocess.CompletedProcess(args, 0, raw, b""),
    )
    output = excluded_ports._read_excluded_port_output()
    assert output is not None
    assert excluded_ports.parse_excluded_port_ranges(output) == [
        excluded_ports.ExcludedPortRange(3000, 3002, True)
    ]


def test_powershell_preserves_non_ascii_exclusion_paths(monkeypatch) -> None:
    folders = [r"C:\Разработка\код", r"C:\Proyectos\diseño"]
    raw = "\r\n".join(folders).encode("utf-8-sig")

    def run(args, **options):
        assert "[Console]::OutputEncoding" in args[-1]
        assert "text" not in options
        return subprocess.CompletedProcess(args, 0, raw, b"")

    monkeypatch.setattr(defender.subprocess, "run", run)
    assert defender._read_exclusions() == (folders, "")


def test_localized_defender_access_denied_uses_stable_error_code(monkeypatch) -> None:
    raw = b"Zugriff verweigert: 0x80070005"
    monkeypatch.setattr(
        defender.subprocess, "run", lambda args, **options: subprocess.CompletedProcess(args, 1, b"", raw)
    )
    assert defender._read_exclusions() == (None, "Run as Administrator to read Defender exclusions")


def test_non_bom_utf16_be_preserves_text() -> None:
    assert decode_command_output("Linux-日本\n".encode("utf-16-be")) == "Linux-日本\n"
