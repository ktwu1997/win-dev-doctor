"""Tests for the local cloud CLI version checks."""

from __future__ import annotations

import subprocess

import pytest

from win_dev_doctor.checks import cloud_cli, dev_tools
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_no_cloud_clients_is_information(monkeypatch) -> None:
    monkeypatch.setattr(cloud_cli.shutil, "which", lambda name: None)
    monkeypatch.setattr(dev_tools.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected command"))
    assert cloud_cli.CloudCliCheck().run().status is Status.INFO


def test_reports_versions_from_windows_shims_and_stderr(monkeypatch) -> None:
    paths = {"aws": "C:/sdk/aws.exe", "az": "C:/sdk/az.cmd", "gcloud": "C:/sdk/gcloud.cmd"}
    versions = {
        paths["aws"]: ("", "aws-cli/2.32.0 Python/3.13.0"),
        paths["az"]: ("azure-cli 2.80.0\nother output", ""),
        paths["gcloud"]: ("Google Cloud SDK 550.0.0\nother output", ""),
    }
    monkeypatch.setattr(cloud_cli.shutil, "which", paths.get)

    def run(command, **kwargs):
        assert command[1:] == ["--version"]
        stdout, stderr = versions[command[0]]
        return subprocess.CompletedProcess(command, 0, stdout, stderr)

    monkeypatch.setattr(dev_tools.subprocess, "run", run)
    result = cloud_cli.CloudCliCheck().run()
    assert result.status is Status.OK
    assert result.details == ["aws-cli/2.32.0 Python/3.13.0", "azure-cli 2.80.0", "Google Cloud SDK 550.0.0"]


def test_failed_version_keeps_other_results(monkeypatch) -> None:
    paths = {"aws": "C:/sdk/aws.exe", "az": "C:/sdk/az.cmd"}
    monkeypatch.setattr(cloud_cli.shutil, "which", paths.get)
    monkeypatch.setattr(
        cloud_cli, "_probe_tool", lambda name, args: "aws-cli/2.32.0" if name == "aws" else None
    )
    result = cloud_cli.CloudCliCheck().run()
    assert result.status is Status.WARN
    assert result.summary.endswith("az")
    assert result.details == ["aws-cli/2.32.0"]


def test_cloud_cli_check_is_discovered() -> None:
    assert [check.id for check in discover_checks(["cloud-cli"])] == ["cloud-cli"]
