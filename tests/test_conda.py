"""Tests for Conda availability and project interpreter precedence."""

from __future__ import annotations

from win_dev_doctor.checks import conda
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def _environment(monkeypatch, tools, prefix=None, active=None):
    for name, value in (("CONDA_PREFIX", prefix), ("CONDA_DEFAULT_ENV", active)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, str(value))
    monkeypatch.setattr(conda.shutil, "which", tools.get)


def test_no_conda_is_informational(monkeypatch) -> None:
    _environment(monkeypatch, {})
    assert conda.CondaCheck().run().status is Status.INFO


def test_reports_available_mamba_without_active_environment(monkeypatch) -> None:
    _environment(monkeypatch, {"micromamba": "micromamba"})
    result = conda.CondaCheck().run()
    assert result.status is Status.OK
    assert result.details == ["micromamba: on PATH"]


def test_base_warns_even_if_conda_is_only_a_shell_function(monkeypatch, tmp_path) -> None:
    _environment(monkeypatch, {}, tmp_path, "base")
    result = conda.CondaCheck().run()
    assert result.status is Status.WARN
    assert "The Conda base environment is active" in result.details


def test_conda_python_shadowing_project_venv(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(conda.sys, "platform", "win32")
    env = tmp_path / "conda-env"
    project_python = tmp_path / ".venv" / "Scripts" / "python.exe"
    project_python.parent.mkdir(parents=True)
    project_python.touch()
    _environment(monkeypatch, {"python": str(env / "python.exe")}, env, "ml")
    assert conda.CondaCheck().run().status is Status.WARN

    _environment(monkeypatch, {"python": str(project_python)}, env, "ml")
    assert conda.CondaCheck().run().status is Status.OK


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["conda"])] == ["conda"]
