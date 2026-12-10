"""Tests for the Terraform / OpenTofu check."""

from __future__ import annotations

from win_dev_doctor.checks import terraform
from win_dev_doctor.models import Status

TERRAFORM_VERSION = "Terraform v1.9.5"
TOFU_VERSION = "OpenTofu v1.8.3"


def _which(*installed: str):
    return lambda binary: f"C:/tools/{binary}.exe" if binary in installed else None


def test_missing_terraform_and_tofu_is_information(monkeypatch) -> None:
    monkeypatch.setattr(terraform.shutil, "which", _which())

    result = terraform.TerraformCheck().run()

    assert result.status is Status.INFO
    assert "not installed" in result.summary


def test_installed_terraform_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(terraform.shutil, "which", _which("terraform"))
    monkeypatch.setattr(terraform, "_cli_version", lambda path: TERRAFORM_VERSION)

    result = terraform.TerraformCheck().run()

    assert result.status is Status.OK
    assert TERRAFORM_VERSION in result.summary
    assert "tofu" not in result.summary


def test_installed_tofu_reports_version(monkeypatch) -> None:
    monkeypatch.setattr(terraform.shutil, "which", _which("tofu"))
    monkeypatch.setattr(terraform, "_cli_version", lambda path: TOFU_VERSION)

    result = terraform.TerraformCheck().run()

    assert result.status is Status.OK
    assert TOFU_VERSION in result.summary


def test_both_installed_report_both_versions(monkeypatch) -> None:
    versions = {
        "C:/tools/terraform.exe": TERRAFORM_VERSION,
        "C:/tools/tofu.exe": TOFU_VERSION,
    }
    monkeypatch.setattr(terraform.shutil, "which", _which("terraform", "tofu"))
    monkeypatch.setattr(terraform, "_cli_version", versions.get)

    result = terraform.TerraformCheck().run()

    assert result.status is Status.OK
    assert TERRAFORM_VERSION in result.summary
    assert TOFU_VERSION in result.summary


def test_version_runs_the_resolved_path(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(terraform.shutil, "which", _which("terraform"))
    monkeypatch.setattr(
        terraform,
        "_cli_version",
        lambda path: calls.append(path) or TERRAFORM_VERSION,
    )

    terraform.TerraformCheck().run()

    assert calls == ["C:/tools/terraform.exe"]


def test_unreadable_version_warns(monkeypatch) -> None:
    monkeypatch.setattr(terraform.shutil, "which", _which("terraform", "tofu"))
    monkeypatch.setattr(
        terraform,
        "_cli_version",
        lambda path: TERRAFORM_VERSION if "terraform" in path else None,
    )

    result = terraform.TerraformCheck().run()

    assert result.status is Status.WARN
    assert "tofu" in result.summary
    assert "could not be read" in result.summary


def test_version_reads_first_output_line(monkeypatch) -> None:
    seen = {}

    class Proc:
        returncode = 0
        stdout = f"{TERRAFORM_VERSION}\non windows_amd64\n"
        stderr = ""

    def run(args, **kwargs):
        seen["args"] = args
        seen["env"] = kwargs.get("env")
        return Proc()

    monkeypatch.setattr(terraform.subprocess, "run", run)

    assert terraform._cli_version("C:/tools/terraform.exe") == TERRAFORM_VERSION
    assert seen["args"] == ["C:/tools/terraform.exe", "-version"]
    assert seen["env"]["CHECKPOINT_DISABLE"] == "1"


def test_version_is_none_on_nonzero_exit(monkeypatch) -> None:
    class Proc:
        returncode = 1
        stdout = ""
        stderr = "error"

    monkeypatch.setattr(terraform.subprocess, "run", lambda *args, **kwargs: Proc())

    assert terraform._cli_version("C:/tools/terraform.exe") is None


def test_version_is_none_when_cli_cannot_start(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise OSError("not found")

    monkeypatch.setattr(terraform.subprocess, "run", fail)

    assert terraform._cli_version("C:/tools/tofu.exe") is None


def test_check_is_discovered() -> None:
    from win_dev_doctor.registry import discover_checks

    assert "terraform" in {check.id for check in discover_checks()}
