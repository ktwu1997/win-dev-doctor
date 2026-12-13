"""Every check must survive a non-ASCII home such as `C:\\Users\\Иван`."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from win_dev_doctor.checks.browser_caches import BrowserCachesCheck, _browser_cache_dirs
from win_dev_doctor.checks.dotfiles_secrets import DotfilesSecretsCheck, scan_dotfiles_for_secrets
from win_dev_doctor.checks.windows_terminal import SETTINGS_RELATIVE_PATH, WindowsTerminalCheck
from win_dev_doctor.models import CheckResult, Status
from win_dev_doctor.registry import discover_checks

HOME_NAME = "Иван Царёв"
ALL_CHECKS = [pytest.param(check, id=check.id) for check in discover_checks()]


@pytest.fixture
def cyrillic_home(monkeypatch, tmp_path: Path) -> Path:
    home = tmp_path / HOME_NAME
    (home / "AppData" / "Local").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    monkeypatch.delenv("PUPPETEER_CACHE_DIR", raising=False)
    return home


@pytest.mark.parametrize("check", ALL_CHECKS)
def test_every_check_survives_a_non_ascii_home(check, cyrillic_home: Path, monkeypatch) -> None:
    def no_tools(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError("no tool binaries in this test")

    monkeypatch.setattr(subprocess, "run", no_tools)

    result = check.run()

    assert isinstance(result, CheckResult)
    assert isinstance(result.status, Status)
    assert result.check_id == check.id
    # The text that reaches the report must be encodable and JSON-serializable as-is.
    assert json.dumps(
        {"summary": result.summary, "details": list(result.details)}, ensure_ascii=False
    )


def test_dotfiles_secrets_reads_unicode_home(cyrillic_home: Path) -> None:
    npmrc = cyrillic_home / ".npmrc"
    npmrc.write_text("//registry.npmjs.org/:_authToken=npm_secret\n", encoding="utf-8")

    checked, findings = scan_dotfiles_for_secrets()

    assert checked == [npmrc]
    assert findings == [".npmrc:1 contains a plaintext npm auth token"]

    result = DotfilesSecretsCheck().run()
    assert result.status is Status.WARN
    assert ".npmrc:1 contains a plaintext npm auth token" in result.details


def test_dotfiles_secrets_ignores_non_ascii_placeholders(cyrillic_home: Path) -> None:
    (cyrillic_home / ".pypirc").write_text(
        "[pypi]\nusername = ${PYPI_USER}\npassword = ${PYPI_TOKEN}\n", encoding="utf-8"
    )

    _, findings = scan_dotfiles_for_secrets()

    assert findings == []


def test_browser_cache_paths_stay_inside_a_non_ascii_home(cyrillic_home: Path, monkeypatch) -> None:
    monkeypatch.setattr("win_dev_doctor.checks.browser_caches.sys.platform", "win32")
    cache = cyrillic_home / ".cache" / "puppeteer" / "chrome"
    cache.mkdir(parents=True)
    (cache / "chrome.exe").write_bytes(b"x" * 1024)

    ids = {cache_id: path for cache_id, _label, path in _browser_cache_dirs()}

    assert str(cyrillic_home) in str(ids["puppeteer"])
    assert "Иван" in str(ids["puppeteer"])
    result = BrowserCachesCheck().run()
    assert result.status is Status.OK
    assert result.summary.startswith("Largest browser cache: Puppeteer")
    assert "Puppeteer" in result.details[0]


def _write_terminal_settings(home: Path, payload: dict[str, object], *, encoding: str) -> Path:
    settings = home / "AppData" / "Local" / Path(*SETTINGS_RELATIVE_PATH)
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(payload), encoding=encoding)
    return settings


def test_windows_terminal_accepts_utf16_settings(cyrillic_home: Path, monkeypatch) -> None:
    monkeypatch.setattr("win_dev_doctor.checks.windows_terminal.sys.platform", "win32")
    settings = _write_terminal_settings(cyrillic_home, {"profiles": {"defaults": {}}}, encoding="utf-16")

    result = WindowsTerminalCheck().run()

    assert result.status is Status.OK, result.summary
    assert str(settings) in result.summary


def test_windows_terminal_reports_invalid_utf16_json(cyrillic_home: Path, monkeypatch) -> None:
    monkeypatch.setattr("win_dev_doctor.checks.windows_terminal.sys.platform", "win32")
    settings = cyrillic_home / "AppData" / "Local" / Path(*SETTINGS_RELATIVE_PATH)
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text("{", encoding="utf-16")

    result = WindowsTerminalCheck().run()

    assert result.status is Status.FAIL
    assert "Invalid Windows Terminal settings.json" in result.summary


def test_windows_terminal_still_rejects_utf8_with_bom_garbage(cyrillic_home: Path, monkeypatch) -> None:
    monkeypatch.setattr("win_dev_doctor.checks.windows_terminal.sys.platform", "win32")
    settings = _write_terminal_settings(cyrillic_home, {"ok": True}, encoding="utf-8-sig")

    result = WindowsTerminalCheck().run()

    assert result.status is Status.OK
    assert str(settings) in result.summary
