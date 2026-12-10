"""Tests for the global Git commit signing config check."""

import shutil

import pytest

from win_dev_doctor.checks import git_signing
from win_dev_doctor.models import Status


@pytest.mark.skipif(shutil.which("git") is None, reason="requires Git")
@pytest.mark.parametrize(
    ("config", "status", "expected"),
    [
        ("[commit]\n gpgsign = true\n[gpg]\n format = ssh\n", Status.OK, "gpg.format=ssh"),
        ("[commit]\n gpgsign = true\n", Status.OK, "gpg.format=openpgp"),
        ("[commit]\n gpgsign = false\n", Status.INFO, "commit.gpgsign=false"),
        ("", Status.INFO, "commit.gpgsign=(not set)"),
        # Git accepts yes/on/1 and a bare key as true, and an empty value as false.
        ("[commit]\n gpgsign = yes\n", Status.OK, "commit.gpgsign=true"),
        ("[commit]\n gpgsign = On\n", Status.OK, "commit.gpgsign=true"),
        ("[commit]\n gpgsign = 1\n", Status.OK, "commit.gpgsign=true"),
        ("[commit]\n gpgsign\n", Status.OK, "commit.gpgsign=true"),
        ("[commit]\n gpgsign =\n", Status.INFO, "commit.gpgsign=false"),
        ("[commit]\n gpgsign = no\n", Status.INFO, "commit.gpgsign=false"),
        ("[commit]\n gpgsign = maybe\n", Status.INFO, "commit.gpgsign=maybe"),
    ],
)
def test_reports_global_signing_config(monkeypatch, tmp_path, config, status, expected):
    config_file = tmp_path / "gitconfig"
    config_file.write_text(config, encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config_file))

    result = git_signing.GitSigningCheck().run()

    assert result.status is status
    assert expected in result.summary
    assert (result.fix_hint is None) is (status is Status.OK)


def test_no_git_is_informational(monkeypatch):
    monkeypatch.setattr(git_signing.shutil, "which", lambda _: None)
    result = git_signing.GitSigningCheck().run()
    assert result.status is Status.INFO
    assert "PATH" in result.summary
