"""`wdd report --share` must strip identity and credentials before anything leaves the machine."""

from __future__ import annotations

import zipfile

from typer.testing import CliRunner

from win_dev_doctor.cli import app
from win_dev_doctor.models import CheckResult, Status
from win_dev_doctor.reporter import sanitize_text

runner = CliRunner()

WINDOWS_HOME = r"C:\Users\jane\AppData\Local\ruff.exe"
POSIX_HOME = "/home/jane/.config/wdd/config.toml"


class _FakeCheck:
    def __init__(self, result: CheckResult) -> None:
        self.result = result

    def run(self) -> CheckResult:
        return self.result


class _FakePathReport:
    entries: list[str] = []
    missing: list[str] = []
    duplicates: list[str] = []
    shadows: list[str] = []


def _patch_single_check(monkeypatch, result: CheckResult) -> None:
    monkeypatch.setattr(
        "win_dev_doctor.cli.discover_checks", lambda selected_ids=None: [_FakeCheck(result)]
    )
    monkeypatch.setattr("win_dev_doctor.cli.inspect_path", lambda: _FakePathReport())
    # The bundle is sanitized with the real account and machine name.
    monkeypatch.setattr("win_dev_doctor.reporter.getpass.getuser", lambda: "jane")
    monkeypatch.setattr("win_dev_doctor.reporter.socket.gethostname", lambda: "DESKTOP-E5EUJ9A")


def test_masks_username_in_windows_and_posix_paths() -> None:
    assert sanitize_text(WINDOWS_HOME, username="jane") == r"C:\Users\<USER>\AppData\Local\ruff.exe"
    assert sanitize_text(POSIX_HOME, username="jane") == "/home/<USER>/.config/wdd/config.toml"
    assert sanitize_text("C:/Users/jane/proj", username="jane") == "C:/Users/<USER>/proj"


def test_masks_bare_username_in_free_text() -> None:
    assert sanitize_text("jane owns this box", username="jane") == "<USER> owns this box"
    # A username that is a prefix of another word must not be rewritten.
    assert sanitize_text("janeway", username="jane") == "janeway"


def test_masks_hostname() -> None:
    text = r"\\DESKTOP-E5EUJ9A\dav, host DESKTOP-E5EUJ9A"
    cleaned = sanitize_text(text, hostname="DESKTOP-E5EUJ9A")
    assert "<HOST>" in cleaned
    assert "DESKTOP-E5EUJ9A" not in cleaned


def test_masks_common_tokens() -> None:
    tokens = [
        "ghp_" + "a" * 36,
        "github_pat_" + "b" * 30,
        "sk-" + "c" * 40,
        "AKIA" + "D" * 16,
        "xoxb-1234567890-abcdefghij",
    ]
    for token in tokens:
        cleaned = sanitize_text(f"value {token} here")
        assert "<TOKEN>" in cleaned
        assert token not in cleaned
    assert sanitize_text("Authorization: Bearer " + "e" * 30) == "Authorization: <TOKEN>"


def test_short_username_is_ignored() -> None:
    assert sanitize_text(WINDOWS_HOME, username="j") == WINDOWS_HOME


def test_sanitizing_twice_is_stable() -> None:
    once = sanitize_text(WINDOWS_HOME, username="jane", hostname="DESKTOP-E5EUJ9A")
    twice = sanitize_text(once, username="jane", hostname="DESKTOP-E5EUJ9A")
    assert once == twice


def test_share_defaults_to_wdd_share_zip_with_redacted_content(tmp_path, monkeypatch) -> None:
    captured = CheckResult(
        "path",
        "PATH Health",
        "path",
        Status.WARN,
        f"ruff lives in {WINDOWS_HOME} on DESKTOP-E5EUJ9A (ghp_{'a' * 36})",
        details=[f"seen by jane at {POSIX_HOME}"],
        fix_hint="Remove jane from the PATH",
    )
    _patch_single_check(monkeypatch, captured)
    monkeypatch.chdir(tmp_path)

    outcome = runner.invoke(app, ["report", "--share", "--quiet", "-f", "md"])
    assert outcome.exit_code == 0, outcome.output

    bundle = tmp_path / "wdd-share.zip"
    assert bundle.exists()
    with zipfile.ZipFile(bundle) as archive:
        joined = "".join(
            archive.read(name).decode("utf-8", "replace")
            for name in archive.namelist()
            if name.endswith((".md", ".html", ".json"))
        )
    assert "jane" not in joined
    assert "DESKTOP-E5EUJ9A" not in joined
    assert "ghp_" not in joined
    assert "<USER>" in joined


def test_share_honours_explicit_bundle_path(tmp_path, monkeypatch) -> None:
    captured = CheckResult("path", "PATH Health", "path", Status.OK, "all good")
    _patch_single_check(monkeypatch, captured)
    target = tmp_path / "nested" / "diag.zip"

    outcome = runner.invoke(app, ["report", "--share", "--quiet", "--bundle", str(target)])
    assert outcome.exit_code == 0, outcome.output
    assert target.exists()


def test_share_overrides_no_redact(tmp_path, monkeypatch) -> None:
    captured = CheckResult("path", "PATH Health", "path", Status.OK, f"home {WINDOWS_HOME}")
    _patch_single_check(monkeypatch, captured)
    monkeypatch.chdir(tmp_path)

    outcome = runner.invoke(app, ["report", "--share", "--no-redact", "--quiet"])
    assert outcome.exit_code == 0, outcome.output
    with zipfile.ZipFile(tmp_path / "wdd-share.zip") as archive:
        joined = "".join(
            archive.read(name).decode("utf-8", "replace") for name in archive.namelist()
        )
    assert "jane" not in joined
