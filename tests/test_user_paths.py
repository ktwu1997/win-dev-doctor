"""Redirected Windows profiles must still resolve ~/.ssh and the global git config."""

from __future__ import annotations

from pathlib import Path

import pytest

from win_dev_doctor import user_paths
from win_dev_doctor.checks import git_config, ssh


@pytest.fixture
def no_registry_documents(monkeypatch):
    monkeypatch.setattr(user_paths, "_registry_documents", lambda: None)


def test_user_home_prefers_an_existing_redirect(tmp_path: Path) -> None:
    stale = tmp_path / "stale"
    real = tmp_path / "real"
    real.mkdir()

    assert user_paths.user_home({"HOME": str(stale), "USERPROFILE": str(real)}) == real


def test_user_home_falls_back_to_the_first_declared_path(tmp_path: Path) -> None:
    env = {"HOME": str(tmp_path / "home"), "USERPROFILE": str(tmp_path / "profile")}

    assert user_paths.user_home(env) == tmp_path / "home"


def test_user_home_handles_homedrive_and_homepath(tmp_path: Path) -> None:
    real = tmp_path / "drive-home"
    real.mkdir()
    anchor = str(real.anchor)
    env = {"HOMEDRIVE": anchor, "HOMEPATH": str(real)[len(anchor):]}

    assert user_paths.user_home(env) == real


def test_documents_prefers_the_registry_target(tmp_path: Path, monkeypatch) -> None:
    documents = tmp_path / "OneDrive" / "Documents"
    documents.mkdir(parents=True)
    monkeypatch.setattr(user_paths, "_registry_documents", lambda: documents)

    assert user_paths.documents_dirs({"USERPROFILE": str(tmp_path)})[0] == documents


def test_documents_uses_onedrive_environment(tmp_path: Path, no_registry_documents) -> None:
    home = tmp_path / "home"
    (home / "OneDrive" / "Documents").mkdir(parents=True)

    env = {"USERPROFILE": str(home), "OneDrive": str(home / "OneDrive")}

    assert user_paths.documents_dirs(env) == [home / "OneDrive" / "Documents"]


def test_find_user_path_searches_documents(tmp_path: Path, no_registry_documents) -> None:
    home = tmp_path / "home"
    key_dir = home / "Documents" / ".ssh"
    key_dir.mkdir(parents=True)

    assert user_paths.find_user_path(".ssh", env={"USERPROFILE": str(home)}) == key_dir


def test_find_user_path_falls_back_to_home_when_nothing_exists(tmp_path: Path, no_registry_documents) -> None:
    home = tmp_path / "home"
    home.mkdir()

    assert user_paths.find_user_path(".gitconfig", env={"USERPROFILE": str(home)}) == home / ".gitconfig"


def test_git_environment_repairs_a_stale_home(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    env = {"HOME": str(tmp_path / "gone"), "USERPROFILE": str(real), "PATH": "/bin"}

    fixed = user_paths.git_environment(env)

    assert fixed["HOME"] == str(real)
    assert fixed["USERPROFILE"] == str(real)
    assert fixed["PATH"] == "/bin"


def test_git_environment_leaves_a_valid_home_alone(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()

    fixed = user_paths.git_environment({"HOME": str(home), "USERPROFILE": str(home)})

    assert fixed["HOME"] == str(home)


def test_git_config_runs_with_the_repaired_home(monkeypatch, tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    missing = tmp_path / "gone"
    captured: dict[str, object] = {}

    class Proc:
        returncode = 1
        stdout = ""

    def fake_run(args, **kwargs):
        captured["env"] = kwargs.get("env")
        return Proc()

    monkeypatch.setenv("HOME", str(missing))
    monkeypatch.setenv("USERPROFILE", str(real))
    monkeypatch.setattr(git_config.subprocess, "run", fake_run)

    assert git_config._git_config_get("user.name") is None
    assert captured["env"]["HOME"] == str(real)


def test_ssh_dir_uses_a_redirected_documents_folder(
    monkeypatch, tmp_path: Path, no_registry_documents
) -> None:
    home = tmp_path / "home"
    key_dir = home / "Documents" / ".ssh"
    key_dir.mkdir(parents=True)
    for variable in ("HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH"):
        monkeypatch.delenv(variable, raising=False)
    for variable in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("USERPROFILE", str(home))

    assert ssh._ssh_dir() == key_dir
