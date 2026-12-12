"""Tests for the current-repo .env tracking check."""

from __future__ import annotations

import subprocess

from win_dev_doctor.checks import repo_hygiene
from win_dev_doctor.models import Status


def _fake_git(*, inside: bool = True, tracked: tuple[str, ...] = (), calls: list | None = None):
    def fake_run(args, **kwargs):
        if calls is not None:
            calls.append((args, kwargs))
        if args[1] == "rev-parse":
            if not inside:
                return subprocess.CompletedProcess(args, 128, "", "fatal: not a git repository")
            return subprocess.CompletedProcess(args, 0, "true\n", "")
        if args[1] == "ls-files":
            return subprocess.CompletedProcess(args, 0, "".join(f"{name}\0" for name in tracked), "")
        raise AssertionError(f"unexpected command: {args}")

    return fake_run


def _patch(monkeypatch, tmp_path, fake_run, git: str | None = "git") -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(repo_hygiene.shutil, "which", lambda binary: git)
    monkeypatch.setattr(repo_hygiene.subprocess, "run", fake_run)


def test_git_missing_is_information(monkeypatch, tmp_path) -> None:
    def fail_run(*args, **kwargs):
        raise AssertionError("git must not be run when it is not on PATH")

    _patch(monkeypatch, tmp_path, fail_run, git=None)

    result = repo_hygiene.RepoHygieneCheck().run()

    assert result.status is Status.INFO
    assert "PATH" in result.summary


def test_outside_git_repo_is_information(monkeypatch, tmp_path) -> None:
    (tmp_path / ".env").write_text("SECRET=value\n", encoding="utf-8")
    _patch(monkeypatch, tmp_path, _fake_git(inside=False))

    result = repo_hygiene.RepoHygieneCheck().run()

    assert result.status is Status.INFO
    assert "not inside a Git" in result.summary


def test_git_timeout_is_information(monkeypatch, tmp_path) -> None:
    def timeout_run(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs.get("timeout"))

    _patch(monkeypatch, tmp_path, timeout_run)

    result = repo_hygiene.RepoHygieneCheck().run()

    assert result.status is Status.INFO


def test_tracked_env_file_warns_without_printing_contents(monkeypatch, tmp_path) -> None:
    (tmp_path / ".env").write_text("API_KEY=super-secret-value\n", encoding="utf-8")
    calls: list = []
    _patch(monkeypatch, tmp_path, _fake_git(tracked=(".env",), calls=calls))

    result = repo_hygiene.RepoHygieneCheck().run()

    assert result.status is Status.WARN
    assert ".env" in result.summary
    assert result.fix_hint is not None
    assert "git rm --cached .env" in result.fix_hint
    assert ".gitignore" in result.fix_hint
    rendered = " ".join([result.summary, *result.details, result.fix_hint])
    assert "super-secret-value" not in rendered
    ls_files = [args for args, _ in calls if args[1] == "ls-files"]
    assert ls_files and ls_files[0][-2:] == [".env", ".env.local"]
    assert all(kwargs.get("timeout") for _, kwargs in calls)


def test_tracked_env_local_warns(monkeypatch, tmp_path) -> None:
    _patch(monkeypatch, tmp_path, _fake_git(tracked=(".env", ".env.local")))

    result = repo_hygiene.RepoHygieneCheck().run()

    assert result.status is Status.WARN
    assert ".env.local" in result.summary
    assert "git rm --cached .env .env.local" in result.fix_hint


def test_untracked_env_files_are_ok(monkeypatch, tmp_path) -> None:
    (tmp_path / ".env").write_text("SECRET=value\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("SECRET=value\n", encoding="utf-8")
    _patch(monkeypatch, tmp_path, _fake_git())

    result = repo_hygiene.RepoHygieneCheck().run()

    assert result.status is Status.OK
    assert ".env" in result.summary
    assert "SECRET" not in result.summary


def test_no_env_files_is_ok(monkeypatch, tmp_path) -> None:
    _patch(monkeypatch, tmp_path, _fake_git())

    result = repo_hygiene.RepoHygieneCheck().run()

    assert result.status is Status.OK


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "repo-hygiene" in {check.id for check in discover_checks()}
