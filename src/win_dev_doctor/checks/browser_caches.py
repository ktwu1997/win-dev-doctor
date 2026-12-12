"""Report disk usage from Playwright and Puppeteer browser caches."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from win_dev_doctor.checks.caches import format_bytes, scan_caches
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_LARGE_CACHE_BYTES = 2 * 1024**3


def _browser_cache_dirs() -> list[tuple[str, str, Path]]:
    home = Path.home()
    if sys.platform == "win32":
        playwright_root = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    elif sys.platform == "darwin":
        playwright_root = home / "Library" / "Caches"
    else:
        configured_root = os.environ.get("XDG_CACHE_HOME")
        playwright_root = (
            Path(configured_root)
            if configured_root and Path(configured_root).is_absolute()
            else home / ".cache"
        )

    playwright = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    puppeteer = Path(os.environ.get("PUPPETEER_CACHE_DIR") or (home / ".cache" / "puppeteer")).expanduser()
    candidates = [("puppeteer", "Puppeteer", puppeteer)]
    # Playwright's special value 0 installs browser binaries within its package.
    if playwright != "0":
        path = Path(playwright).expanduser() if playwright else playwright_root / "ms-playwright"
        candidates.insert(0, ("playwright", "Playwright", path))
    return [(id_, label, path.resolve()) for id_, label, path in candidates]


class BrowserCachesCheck(BaseCheck):
    id = "browser-caches"
    name = "Browser automation caches"
    category = "performance"
    description = "Measure downloaded browser binaries in Playwright and Puppeteer caches."
    order = 93

    def run(self) -> CheckResult:
        caches = scan_caches(_browser_cache_dirs())
        if not caches:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "No browser automation cache data found"
            )

        largest = max(caches, key=lambda cache: cache.size_bytes)
        size = format_bytes(largest.size_bytes)
        details = [f"{cache.name}: {format_bytes(cache.size_bytes)}" for cache in caches]
        status = Status.WARN if largest.size_bytes >= _LARGE_CACHE_BYTES else Status.OK
        return CheckResult(
            self.id,
            self.name,
            self.category,
            status,
            f"Largest browser cache: {largest.name} ({size})",
            details,
        )
