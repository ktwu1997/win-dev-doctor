"""Check explicit shell selection for completion output."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from win_dev_doctor.cli import app


@pytest.mark.parametrize("shell", ["powershell", "pwsh"])
def test_completion_generates_powershell_script(shell) -> None:
    result = CliRunner().invoke(app, ["completion", shell])
    assert result.exit_code == 0
    assert "Register-ArgumentCompleter" in result.output
    assert "_WDD_COMPLETE" in result.output
    assert "wdd" in result.output


def test_completion_generates_bash_even_when_called_from_another_shell() -> None:
    result = CliRunner().invoke(app, ["completion", "bash"])
    assert result.exit_code == 0
    assert "_wdd_completion" in result.output
    assert "complete" in result.output
    assert "Register-ArgumentCompleter" not in result.output


def test_completion_rejects_unknown_shell() -> None:
    result = CliRunner().invoke(app, ["completion", "unknown"])
    assert result.exit_code == 2


@pytest.fixture
def completion_home(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    return home


def test_completion_install_bash_appends_source_line_once_with_backup(completion_home) -> None:
    bashrc = completion_home / ".bashrc"
    bashrc.write_text("alias ll='ls -l'", encoding="utf-8")

    result = CliRunner().invoke(app, ["completion", "bash", "--install"], input="y\n")

    assert result.exit_code == 0, result.output
    assert bashrc.read_text(encoding="utf-8") == "alias ll='ls -l'\nsource ~/.config/wdd/completion.bash\n"
    assert (completion_home / ".bashrc.bak").read_text(encoding="utf-8") == "alias ll='ls -l'"
    script = completion_home / ".config" / "wdd" / "completion.bash"
    assert "_wdd_completion" in script.read_text(encoding="utf-8")

    again = CliRunner().invoke(app, ["completion", "bash", "--install", "--yes"])

    assert again.exit_code == 0, again.output
    assert "already" in again.output
    assert bashrc.read_text(encoding="utf-8").count("completion.bash") == 1


def test_completion_install_declined_leaves_profile_untouched(completion_home) -> None:
    bashrc = completion_home / ".bashrc"
    bashrc.write_text("export A=1\n", encoding="utf-8")

    result = CliRunner().invoke(app, ["completion", "bash", "--install"], input="n\n")

    assert result.exit_code == 0, result.output
    assert "Aborted" in result.output
    assert bashrc.read_text(encoding="utf-8") == "export A=1\n"
    assert not (completion_home / ".bashrc.bak").exists()
    assert not (completion_home / ".config").exists()


@pytest.mark.parametrize(("shell", "executable"), [("powershell", "powershell"), ("pwsh", "pwsh")])
def test_completion_install_powershell_uses_reported_profile(
    monkeypatch, tmp_path, completion_home, shell, executable
) -> None:
    profile = tmp_path / "Documents" / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout=f"{profile}\r\n".encode())

    monkeypatch.setattr("win_dev_doctor.cli.subprocess.run", fake_run)

    result = CliRunner().invoke(app, ["completion", shell, "--install", "-y"])

    assert result.exit_code == 0, result.output
    assert calls[0][0] == executable
    assert "$PROFILE.CurrentUserCurrentHost" in calls[0][-1]
    assert profile.read_text(encoding="utf-8") == ". (Join-Path $env:LOCALAPPDATA 'wdd-completion.ps1')\n"
    assert not profile.with_name(profile.name + ".bak").exists()
    script = tmp_path / "localappdata" / "wdd-completion.ps1"
    assert "Register-ArgumentCompleter" in script.read_text(encoding="utf-8")


def test_completion_install_fails_when_powershell_profile_is_unknown(monkeypatch, completion_home) -> None:
    def fake_run(cmd, **kwargs):
        raise FileNotFoundError(cmd[0])

    monkeypatch.setattr("win_dev_doctor.cli.subprocess.run", fake_run)

    result = CliRunner().invoke(app, ["completion", "pwsh", "--install", "--yes"])

    assert result.exit_code == 1
    assert "$PROFILE" in result.output
