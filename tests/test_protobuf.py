"""Tests for the Protobuf / buf / gRPC toolchain check."""

from __future__ import annotations

import os

from win_dev_doctor.checks import protobuf
from win_dev_doctor.models import Status

VERSIONS = {"protoc": "25.1", "buf": "1.28.1", "grpcurl": "1.8.9"}


def _which(*available: str):
    return lambda binary: f"/usr/bin/{binary}" if binary in available else None


def _version_from(versions: dict[str, str | None]):
    return lambda executable, flag: versions[os.path.basename(executable)]


def test_no_tools_is_information(monkeypatch) -> None:
    monkeypatch.setattr(protobuf.shutil, "which", _which())

    result = protobuf.ProtobufCheck().run()

    assert result.status is Status.INFO
    assert "not used" in result.summary


def test_found_tools_report_versions(monkeypatch) -> None:
    monkeypatch.setattr(protobuf.shutil, "which", _which("protoc", "buf", "grpcurl"))
    monkeypatch.setattr(protobuf, "_tool_version", _version_from(VERSIONS))
    monkeypatch.setattr(protobuf, "_protoc_copies", lambda path_value: ["/usr/bin/protoc"])

    result = protobuf.ProtobufCheck().run()

    assert result.status is Status.OK
    assert "protoc 25.1" in result.summary
    assert "buf 1.28.1" in result.summary
    assert "grpcurl 1.8.9" in result.summary


def test_missing_tools_are_listed_in_details(monkeypatch) -> None:
    monkeypatch.setattr(protobuf.shutil, "which", _which("buf"))
    monkeypatch.setattr(protobuf, "_tool_version", _version_from(VERSIONS))

    result = protobuf.ProtobufCheck().run()

    assert result.status is Status.OK
    assert result.summary == "Found buf 1.28.1"
    assert "protoc: not on PATH" in result.details
    assert "grpcurl: not on PATH" in result.details


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(protobuf.shutil, "which", _which("buf"))
    monkeypatch.setattr(protobuf, "_tool_version", lambda executable, flag: None)

    result = protobuf.ProtobufCheck().run()

    assert result.status is Status.WARN
    assert "could not be read" in result.summary
    assert "buf --version" in result.fix_hint


def test_protoc_copies_with_different_versions_warn(monkeypatch) -> None:
    copies = ["/opt/old/protoc", "/usr/bin/protoc"]
    versions = {"/usr/bin/protoc": "25.1", "/opt/old/protoc": "3.21.12"}
    monkeypatch.setattr(
        protobuf.shutil, "which", lambda binary: "/opt/old/protoc" if binary == "protoc" else None
    )
    monkeypatch.setattr(protobuf, "_tool_version", lambda executable, flag: versions[executable])
    monkeypatch.setattr(protobuf, "_protoc_copies", lambda path_value: copies)

    result = protobuf.ProtobufCheck().run()

    assert result.status is Status.WARN
    assert "different versions" in result.summary
    assert "3.21.12" in result.summary and "25.1" in result.summary
    assert any("/opt/old/protoc" in line and "active" in line for line in result.details)
    assert "where.exe protoc" in result.fix_hint


def test_protoc_copies_with_same_version_are_ok(monkeypatch) -> None:
    copies = ["/opt/a/protoc", "/opt/b/protoc"]
    monkeypatch.setattr(
        protobuf.shutil, "which", lambda binary: "/opt/a/protoc" if binary == "protoc" else None
    )
    monkeypatch.setattr(protobuf, "_tool_version", lambda executable, flag: "25.1")
    monkeypatch.setattr(protobuf, "_protoc_copies", lambda path_value: copies)

    result = protobuf.ProtobufCheck().run()

    assert result.status is Status.OK
    assert result.summary == "Found protoc 25.1"


class _Proc:
    def __init__(self, stdout: str = "", stderr: str = "", returncode: int = 0) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def test_version_parses_protoc_output(monkeypatch) -> None:
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return _Proc(stdout="libprotoc 25.1\n")

    monkeypatch.setattr(protobuf.subprocess, "run", run)

    assert protobuf._tool_version(r"C:\tools\protoc.exe", "--version") == "25.1"
    assert calls == [[r"C:\tools\protoc.exe", "--version"]]


def test_version_parses_buf_output(monkeypatch) -> None:
    monkeypatch.setattr(protobuf.subprocess, "run", lambda *args, **kwargs: _Proc(stdout="1.28.1\n"))

    assert protobuf._tool_version("buf", "--version") == "1.28.1"


def test_version_parses_grpcurl_output_on_stdout_or_stderr(monkeypatch) -> None:
    monkeypatch.setattr(protobuf.subprocess, "run", lambda *args, **kwargs: _Proc(stdout="grpcurl v1.8.9\n"))
    assert protobuf._tool_version("grpcurl", "-version") == "1.8.9"

    monkeypatch.setattr(
        protobuf.subprocess, "run", lambda *args, **kwargs: _Proc(stdout="\n", stderr="grpcurl.exe v1.8.9\n")
    )
    assert protobuf._tool_version("grpcurl", "-version") == "1.8.9"


def test_version_keeps_unparsed_first_line(monkeypatch) -> None:
    monkeypatch.setattr(
        protobuf.subprocess,
        "run",
        lambda *args, **kwargs: _Proc(stderr="grpcurl dev build <no version set>\n"),
    )

    assert protobuf._tool_version("grpcurl", "-version") == "grpcurl dev build <no version set>"


def test_version_is_none_on_nonzero_exit_or_empty_output(monkeypatch) -> None:
    monkeypatch.setattr(
        protobuf.subprocess, "run", lambda *args, **kwargs: _Proc(stderr="error", returncode=1)
    )
    assert protobuf._tool_version("protoc", "--version") is None

    monkeypatch.setattr(protobuf.subprocess, "run", lambda *args, **kwargs: _Proc())
    assert protobuf._tool_version("protoc", "--version") is None


def test_version_is_none_when_tool_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(protobuf.subprocess, "run", fail)

    assert protobuf._tool_version("protoc", "--version") is None


def test_protoc_copies_lists_each_directory_once_in_path_order(tmp_path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    empty = tmp_path / "empty"
    for folder in (first, second, empty):
        folder.mkdir()
    (first / "protoc.exe").write_text("")
    (second / "protoc").write_text("")
    path_value = os.pathsep.join([str(empty), f'"{first}"', str(second), str(first), ""])

    assert protobuf._protoc_copies(path_value) == [str(first / "protoc.exe"), str(second / "protoc")]


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "protobuf" in {check.id for check in discover_checks()}
