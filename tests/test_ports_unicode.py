"""`wdd ports` / `wdd kill --name` with non-ASCII process names and paths."""

from __future__ import annotations

import json
import unicodedata
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from win_dev_doctor.checks import ports
from win_dev_doctor.cli import app

CJK_EXE = "记事本.exe"
CJK_PATH = "C:\\工具\\记事本\\记事本.exe"


def test_named_process_match_is_unicode_and_form_insensitive(monkeypatch) -> None:
    monkeypatch.setattr(ports.sys, "platform", "win32")
    monkeypatch.setattr(ports.os, "getpid", lambda: 100)
    nfc_name = unicodedata.normalize("NFC", "café.exe")
    processes = [
        SimpleNamespace(pid=201, info={"name": nfc_name, "create_time": 10.0}),
        SimpleNamespace(pid=202, info={"name": CJK_EXE, "create_time": 11.0}),
    ]
    monkeypatch.setattr(ports.psutil, "process_iter", lambda attrs: processes)

    nfd_query = unicodedata.normalize("NFD", "café")
    assert ports.list_named_processes(nfd_query) == [ports.NamedProcess(201, nfc_name, 10.0)]
    assert ports.list_named_processes("记事本") == [ports.NamedProcess(202, CJK_EXE, 11.0)]


def test_named_process_match_stays_exact_for_other_names(monkeypatch) -> None:
    monkeypatch.setattr(ports.sys, "platform", "win32")
    monkeypatch.setattr(ports.os, "getpid", lambda: 100)
    processes = [SimpleNamespace(pid=201, info={"name": "记事本助手.exe", "create_time": 10.0})]
    monkeypatch.setattr(ports.psutil, "process_iter", lambda attrs: processes)

    assert ports.list_named_processes("记事本") == []


def test_describe_pid_keeps_non_ascii_name_and_path(monkeypatch) -> None:
    process = SimpleNamespace(
        name=lambda: CJK_EXE,
        exe=lambda: CJK_PATH,
        cmdline=lambda: [CJK_PATH, "--port", "3000"],
    )
    monkeypatch.setattr(ports.psutil, "Process", lambda pid: process)

    name, exe, cmdline, preview = ports._describe_pid(4321)

    assert name == CJK_EXE
    assert exe == CJK_PATH
    assert cmdline == f"{CJK_PATH} --port 3000"
    assert CJK_PATH in preview


def test_describe_pid_survives_undecodable_command_line(monkeypatch) -> None:
    def boom() -> list[str]:
        raise UnicodeDecodeError("gbk", b"\xff", 0, 1, "invalid multibyte sequence")

    process = SimpleNamespace(name=lambda: CJK_EXE, exe=lambda: CJK_PATH, cmdline=boom)
    monkeypatch.setattr(ports.psutil, "Process", lambda pid: process)

    assert ports._describe_pid(4321) == (CJK_EXE, CJK_PATH, "", "")


def test_describe_pid_survives_undecodable_name(monkeypatch) -> None:
    def boom() -> str:
        raise UnicodeDecodeError("gbk", b"\xff", 0, 1, "invalid multibyte sequence")

    process = SimpleNamespace(name=boom, exe=lambda: CJK_PATH, cmdline=lambda: [])
    monkeypatch.setattr(ports.psutil, "Process", lambda pid: process)

    assert ports._describe_pid(4321) == ("<unknown>", "", "", "")


def test_ports_json_prints_non_ascii_literals(monkeypatch) -> None:
    entries = [
        SimpleNamespace(
            port=3000,
            address="127.0.0.1",
            pid=4321,
            process_name=CJK_EXE,
            exe=CJK_PATH,
            command_preview=f"{CJK_PATH} --port 3000",
        )
    ]
    monkeypatch.setattr("win_dev_doctor.cli.list_listening_ports", lambda **kwargs: entries)

    result = CliRunner().invoke(app, ["ports", "--port", "3000", "--json"])

    assert result.exit_code == 0, result.output
    assert CJK_EXE in result.output
    assert "记事本" in result.output
    assert "\\u" not in result.output
    payload = json.loads(result.output)
    assert payload[0]["process"] == CJK_EXE
    assert payload[0]["exe"] == CJK_PATH


def test_ports_table_prints_non_ascii_names(monkeypatch) -> None:
    entries = [
        SimpleNamespace(
            port=3000,
            address="127.0.0.1",
            pid=4321,
            process_name=CJK_EXE,
            exe=CJK_PATH,
            command_preview="",
        )
    ]
    monkeypatch.setattr("win_dev_doctor.cli.list_listening_ports", lambda **kwargs: entries)

    result = CliRunner().invoke(app, ["ports", "--all"])

    assert result.exit_code == 0, result.output
    assert CJK_EXE in result.output


def test_kill_named_previews_non_ascii_process(monkeypatch) -> None:
    match = ports.NamedProcess(4321, CJK_EXE, 10.0)
    monkeypatch.setattr("win_dev_doctor.cli.list_named_processes", lambda name: [match])

    result = CliRunner().invoke(app, ["kill", "--name", "记事本", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert f"Would stop {CJK_EXE} (PID 4321)" in result.output


@pytest.mark.parametrize("name", [CJK_EXE, "记事本"])
def test_kill_named_accepts_non_ascii_name(monkeypatch, name: str) -> None:
    match = ports.NamedProcess(4321, CJK_EXE, 10.0)
    seen: list[str] = []

    def fake_list(wanted: str) -> list[ports.NamedProcess]:
        seen.append(wanted)
        return [match]

    monkeypatch.setattr("win_dev_doctor.cli.list_named_processes", fake_list)
    monkeypatch.setattr("win_dev_doctor.cli.stop_named_processes", lambda matches, *, force: (matches, []))

    result = CliRunner().invoke(app, ["kill", "--name", name, "--yes"])

    assert result.exit_code == 0, result.output
    assert seen == [name]
    assert f"Stopped {CJK_EXE} (PID 4321)" in result.output
