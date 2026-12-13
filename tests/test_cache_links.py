"""Cache cleaning and sizing must never escape through a symlink or a junction."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from win_dev_doctor.checks.caches import clean_cache_dir, directory_size


def _dir_symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:  # pragma: no cover - depends on Windows privileges
        pytest.skip(f"directory symlinks unavailable: {exc}")


def _junction(link: Path, target: Path) -> None:
    result = subprocess.run(
        f'cmd /c mklink /J "{link}" "{target}"',
        shell=False,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:  # pragma: no cover - unusual on Windows
        pytest.skip(f"junctions unavailable: {result.stdout.strip() or result.stderr.strip()}")


def _populate(cache: Path, outside: Path) -> None:
    cache.mkdir()
    outside.mkdir()
    (outside / "keep.txt").write_text("do not delete", encoding="utf-8")
    (outside / "big.bin").write_bytes(b"x" * 8192)
    (cache / "small.bin").write_bytes(b"y" * 1024)


def test_directory_size_does_not_measure_link_targets(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    outside = tmp_path / "outside"
    _populate(cache, outside)
    _dir_symlink(cache / "escape", outside)

    assert directory_size(cache) == 1024


def test_full_clean_unlinks_a_directory_symlink(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    outside = tmp_path / "outside"
    _populate(cache, outside)
    _dir_symlink(cache / "escape", outside)

    reclaimed, failed = clean_cache_dir(cache)

    assert failed == 0
    assert reclaimed == 1024
    assert (outside / "keep.txt").read_text(encoding="utf-8") == "do not delete"
    assert (outside / "big.bin").exists()
    assert not os.path.lexists(cache / "escape")


def test_aged_clean_unlinks_a_directory_symlink(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    outside = tmp_path / "outside"
    _populate(cache, outside)
    _dir_symlink(cache / "escape", outside)

    # A cutoff past every mtime keeps "older than" unambiguous on coarse clocks.
    _reclaimed, failed = clean_cache_dir(cache, older_than_days=0, _now=time.time() + 60)

    assert failed == 0
    assert (outside / "keep.txt").exists()
    assert not os.path.lexists(cache / "escape")
    assert not (cache / "small.bin").exists()


def test_deep_link_inside_a_subdirectory_is_not_followed(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    outside = tmp_path / "outside"
    _populate(cache, outside)
    nested = cache / "wheels" / "nested"
    nested.mkdir(parents=True)
    (nested / "pkg.whl").write_bytes(b"z" * 512)
    _dir_symlink(nested / "escape", outside)

    # A cutoff past every mtime keeps "older than" unambiguous on coarse clocks.
    _reclaimed, failed = clean_cache_dir(cache, older_than_days=0, _now=time.time() + 60)

    assert failed == 0
    assert (outside / "keep.txt").exists()
    assert not os.path.lexists(nested / "escape")


@pytest.mark.skipif(sys.platform != "win32", reason="junctions only exist on Windows")
def test_full_clean_unlinks_a_junction(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    outside = tmp_path / "outside"
    _populate(cache, outside)
    _junction(cache / "escape", outside)

    reclaimed, failed = clean_cache_dir(cache)

    assert failed == 0
    assert reclaimed == 1024
    assert (outside / "keep.txt").exists()
    assert not os.path.lexists(cache / "escape")


@pytest.mark.skipif(sys.platform != "win32", reason="junctions only exist on Windows")
def test_junction_target_is_not_measured(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    outside = tmp_path / "outside"
    _populate(cache, outside)
    _junction(cache / "escape", outside)

    assert directory_size(cache) == 1024
