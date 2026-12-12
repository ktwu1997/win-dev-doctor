"""Check explicit shell selection for completion output."""

from __future__ import annotations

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
