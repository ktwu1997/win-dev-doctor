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
    if status is Status.OK:
        config += "[user]\n signingkey = sample-signing-key\n"
    config_file.write_text(config, encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config_file))
    git = shutil.which("git")
    monkeypatch.setattr(
        git_signing.shutil, "which", {"git": git, "gpg": "gpg", "ssh-keygen": "ssh-keygen"}.get
    )

    result = git_signing.GitSigningCheck().run()

    assert result.status is status
    assert expected in result.summary
    assert (result.fix_hint is None) is (status is Status.OK)


def test_missing_signer_and_key_warn(monkeypatch):
    monkeypatch.setattr(
        git_signing, "_git_config_get", lambda key, **options: {"commit.gpgsign": "true"}.get(key)
    )
    monkeypatch.setattr(git_signing.shutil, "which", {"git": "git"}.get)
    result = git_signing.GitSigningCheck().run()
    assert result.status is Status.WARN
    assert result.details == [
        "The openpgp signing program could not be found",
        "No explicit user.signingkey is configured",
    ]


def test_legacy_openpgp_program_and_configured_key_are_respected(monkeypatch):
    config = {"commit.gpgsign": "true", "gpg.program": "custom-gpg", "user.signingkey": "example-key-id"}
    monkeypatch.setattr(git_signing, "_git_config_get", lambda key, **options: config.get(key))
    monkeypatch.setattr(git_signing.shutil, "which", {"git": "git", "custom-gpg": "custom-gpg"}.get)
    result = git_signing.GitSigningCheck().run()
    assert result.status is Status.OK
    assert "example-key-id" not in str(result.to_dict())


def test_ssh_can_use_configured_command_to_choose_the_key(monkeypatch):
    config = {"commit.gpgsign": "true", "gpg.format": "ssh", "gpg.ssh.defaultKeyCommand": "choose-key"}
    monkeypatch.setattr(git_signing, "_git_config_get", lambda key, **options: config.get(key))
    monkeypatch.setattr(git_signing.shutil, "which", {"git": "git", "ssh-keygen": "ssh-keygen"}.get)
    assert git_signing.GitSigningCheck().run().status is Status.OK


def test_no_git_is_informational(monkeypatch):
    monkeypatch.setattr(git_signing.shutil, "which", lambda _: None)
    result = git_signing.GitSigningCheck().run()
    assert result.status is Status.INFO
    assert "PATH" in result.summary
