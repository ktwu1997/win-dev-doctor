"""Test default and configured browser cache locations without real browsers."""

from __future__ import annotations

import pytest

from win_dev_doctor.checks import browser_caches
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


@pytest.fixture
def cache_home(monkeypatch, tmp_path):
    monkeypatch.setattr(browser_caches.Path, "home", lambda: tmp_path)
    for name in ("LOCALAPPDATA", "XDG_CACHE_HOME", "PLAYWRIGHT_BROWSERS_PATH", "PUPPETEER_CACHE_DIR"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.mark.parametrize(
    ("platform", "root"),
    [
        ("win32", "AppData/Local"),
        ("darwin", "Library/Caches"),
        ("linux", ".cache"),
    ],
)
def test_scans_platform_cache_defaults(monkeypatch, cache_home, platform, root) -> None:
    monkeypatch.setattr(browser_caches.sys, "platform", platform)
    playwright = cache_home / root / "ms-playwright"
    puppeteer = cache_home / ".cache" / "puppeteer"
    for folder, data in ((playwright, b"browser"), (puppeteer, b"chrome")):
        folder.mkdir(parents=True)
        (folder / "version").write_bytes(data)

    result = browser_caches.BrowserCachesCheck().run()
    assert result.status is Status.OK
    assert result.details == ["Playwright: 7 B", "Puppeteer: 6 B"]


def test_overrides_and_large_cache_warning(monkeypatch, cache_home) -> None:
    path = cache_home / "custom browsers"
    path.mkdir()
    (path / "metadata").write_bytes(b"abcd")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "0")
    monkeypatch.setenv("PUPPETEER_CACHE_DIR", str(path))
    monkeypatch.setattr(browser_caches, "_LARGE_CACHE_BYTES", 4)

    result = browser_caches.BrowserCachesCheck().run()
    assert result.status is Status.WARN
    assert result.details == ["Puppeteer: 4 B"]


def test_missing_browser_caches_are_informational(cache_home) -> None:
    assert browser_caches.BrowserCachesCheck().run().status is Status.INFO


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["browser-caches"])] == ["browser-caches"]
