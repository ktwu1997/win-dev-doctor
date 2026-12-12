"""Exercise Python environment and pip diagnostics without invoking package managers."""

from __future__ import annotations

import pytest

from win_dev_doctor.checks import python_env
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


@pytest.fixture
def workspace(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in ("VIRTUAL_ENV", "CONDA_PREFIX", "PIP_USER", "PIP_REQUIRE_VIRTUALENV"):
        monkeypatch.delenv(key, raising=False)
    return tmp_path


@pytest.mark.parametrize("activation", ["VIRTUAL_ENV", "CONDA_PREFIX"])
def test_project_environment_can_be_active(monkeypatch, workspace, activation) -> None:
    project = workspace / ".venv"
    project.mkdir()
    monkeypatch.setattr(python_env.shutil, "which", lambda command: None)
    assert python_env.PythonEnvCheck().run().status is Status.WARN

    monkeypatch.setenv(activation, str(project))
    assert python_env.PythonEnvCheck().run().status is Status.OK


@pytest.mark.parametrize(
    ("pip_user", "require_venv", "have_uv", "status"),
    [
        ("false", "0", False, Status.WARN),
        ("yes", "0", False, Status.OK),
        ("0", "1", False, Status.OK),
        ("0", "0", True, Status.OK),
    ],
)
def test_pip_outside_environment_honors_explicit_settings(
    monkeypatch, workspace, pip_user, require_venv, have_uv, status
) -> None:
    (workspace / "pyproject.toml").touch()
    paths = {"pip": "pip"}
    if have_uv:
        paths["uv"] = "uv"
    monkeypatch.setattr(python_env.shutil, "which", paths.get)
    monkeypatch.setenv("PIP_USER", pip_user)
    monkeypatch.setenv("PIP_REQUIRE_VIRTUALENV", require_venv)
    assert python_env.PythonEnvCheck().run().status is status


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["python-env"])] == ["python-env"]
