"""Tests for the SSH key and ssh-agent check."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from win_dev_doctor.checks import ssh
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks

SECRET = "sample private key material"


@pytest.fixture
def ssh_dir(monkeypatch, tmp_path):
    directory = tmp_path / ".ssh"
    directory.mkdir()
    monkeypatch.setattr(ssh, "_ssh_dir", lambda: directory)
    monkeypatch.setattr(ssh.shutil, "which", lambda name: f"/usr/bin/{name}")
    return directory


def _agent(monkeypatch, code):
    monkeypatch.setattr(ssh, "_agent_exit_code", lambda executable: code)


def test_reports_found_keys_without_reading_them(monkeypatch, ssh_dir) -> None:
    for name in ("id_rsa", "id_ed25519"):
        (ssh_dir / name).write_text(SECRET, encoding="utf-8")
    _agent(monkeypatch, 0)

    def refuse(*args, **kwargs):
        raise AssertionError("private key contents must not be read")

    monkeypatch.setattr(Path, "open", refuse)
    monkeypatch.setattr(Path, "read_text", refuse)
    monkeypatch.setattr(Path, "read_bytes", refuse)

    result = ssh.SshCheck().run()

    assert result.status is Status.OK
    assert "id_ed25519, id_rsa" in result.summary
    assert SECRET not in str(result.to_dict())


def test_public_key_alone_does_not_count(monkeypatch, ssh_dir) -> None:
    (ssh_dir / "id_ed25519.pub").write_text("ssh-ed25519 AAAA", encoding="utf-8")
    (ssh_dir / "id_rsa").mkdir()
    _agent(monkeypatch, 0)

    result = ssh.SshCheck().run()

    assert result.status is Status.WARN
    assert "No SSH key" in result.summary
    assert result.fix_hint is not None and "ssh-keygen -t ed25519" in result.fix_hint


def test_missing_ssh_directory_warns(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(ssh, "_ssh_dir", lambda: tmp_path / "missing")
    monkeypatch.setattr(ssh.shutil, "which", lambda name: f"/usr/bin/{name}")
    _agent(monkeypatch, 2)

    result = ssh.SshCheck().run()

    assert result.status is Status.WARN
    assert "ssh-keygen -t ed25519" in (result.fix_hint or "")
    assert "ssh-agent is not reachable" in result.details


@pytest.mark.parametrize(
    ("code", "status", "detail"),
    [
        (0, Status.OK, "ssh-agent is reachable and has identities loaded"),
        (1, Status.INFO, "ssh-agent is reachable but has no identities loaded"),
        (2, Status.WARN, "ssh-agent is not reachable"),
        (None, Status.WARN, "ssh-agent status could not be read"),
    ],
)
def test_agent_exit_codes(monkeypatch, ssh_dir, code, status, detail) -> None:
    (ssh_dir / "id_ed25519").touch()
    _agent(monkeypatch, code)

    result = ssh.SshCheck().run()

    assert result.status is status
    assert result.summary == f"SSH key found (id_ed25519); {detail}"
    assert (result.fix_hint is None) is (status is Status.OK)


@pytest.mark.parametrize(("os_name", "hint"), [("nt", "Start-Service ssh-agent"), ("posix", "ssh-agent -s")])
def test_unreachable_agent_hint_matches_platform(monkeypatch, ssh_dir, os_name, hint) -> None:
    (ssh_dir / "id_ed25519").touch()
    _agent(monkeypatch, 2)
    monkeypatch.setattr(ssh.os, "name", os_name)

    assert hint in (ssh.SshCheck().run().fix_hint or "")


def test_missing_openssh_is_informational(monkeypatch, ssh_dir) -> None:
    monkeypatch.setattr(ssh.shutil, "which", lambda name: None)

    def fail(executable):
        raise AssertionError("ssh-add must not run when it is not on PATH")

    monkeypatch.setattr(ssh, "_agent_exit_code", fail)

    result = ssh.SshCheck().run()

    assert result.status is Status.INFO
    assert "skipped" in result.summary


def test_agent_exit_code_discards_output(monkeypatch) -> None:
    calls = []

    class Proc:
        returncode = 1

    def run(args, **kwargs):
        calls.append((args, kwargs))
        return Proc()

    monkeypatch.setattr(ssh.subprocess, "run", run)

    assert ssh._agent_exit_code("ssh-add") == 1
    args, kwargs = calls[0]
    assert args == ["ssh-add", "-l"]
    assert kwargs["stdout"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.DEVNULL


@pytest.mark.parametrize("error", [OSError("not found"), subprocess.TimeoutExpired("ssh-add", 3)])
def test_agent_exit_code_is_none_when_ssh_add_fails(monkeypatch, error) -> None:
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(ssh.subprocess, "run", fail)

    assert ssh._agent_exit_code("ssh-add") is None


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["ssh"])] == ["ssh"]
