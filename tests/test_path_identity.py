"""The report and the fixer must agree on what counts as the same PATH entry."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from win_dev_doctor.checks.path_health import inspect_path
from win_dev_doctor.fixer import clean_path_entries
from win_dev_doctor.path_norm import path_key


def _variants(directory: Path) -> list[tuple[str, str]]:
    text = str(directory)
    cases = [
        ("plain", text),
        ("trailing separator", text + os.sep),
        ("dot segment", text + os.sep + "."),
        ("redundant separator", text + os.sep + os.sep),
    ]
    if os.altsep:
        cases.append(("forward slashes", text.replace(os.sep, os.altsep)))
    if sys.platform == "win32":
        cases.append(("upper case", text.upper()))
    return cases


LABELS = [
    "plain",
    "trailing separator",
    "dot segment",
    "redundant separator",
    "forward slashes",
    "upper case",
]


@pytest.mark.parametrize("label", LABELS)
def test_report_and_fixer_agree_on_duplicate_spellings(tmp_path: Path, label: str) -> None:
    directory = tmp_path / "Tools"
    directory.mkdir()
    lookup = dict(_variants(directory))
    if label not in lookup:
        pytest.skip(f"{label} does not apply on {sys.platform}")
    spelling = lookup[label]
    raw = os.pathsep.join([str(directory), spelling])

    report = inspect_path(raw)
    plan = clean_path_entries(raw)

    assert report.duplicates == [spelling]
    assert plan.removed_duplicates == [spelling]
    assert plan.raw_after == str(directory)


def test_two_spellings_of_one_missing_folder_are_the_same_entry(tmp_path: Path) -> None:
    missing = tmp_path / "gone"

    raw = os.pathsep.join([str(missing), str(missing) + os.sep])

    report = inspect_path(raw)
    plan = clean_path_entries(raw)

    assert report.missing == [str(missing)]
    assert report.duplicates == [str(missing) + os.sep]
    assert plan.removed_duplicates == [str(missing) + os.sep]


def test_relative_and_absolute_spellings_are_the_same_entry(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tools").mkdir()

    report = inspect_path(os.pathsep.join(["tools", "tools"]))
    plan = clean_path_entries(os.pathsep.join(["tools", str(tmp_path / "tools")]))

    assert report.duplicates == ["tools"]
    assert plan.removed_duplicates == [str(tmp_path / "tools")]


def test_path_key_prefers_the_filesystem_object(tmp_path: Path) -> None:
    directory = tmp_path / "Tools"
    directory.mkdir()

    assert path_key(str(directory)) == path_key(str(directory) + os.sep)
    assert path_key(str(directory))[0] == "object"
    assert path_key(str(tmp_path / "missing")) == path_key(str(tmp_path / "missing") + os.sep)


@pytest.mark.skipif(sys.platform != "win32", reason="8.3 short names only exist on Windows")
def test_short_names_match_their_long_spelling() -> None:
    short = r"C:\PROGRA~1"
    long_spelling = r"C:\Program Files"
    if not (Path(short).exists() and Path(long_spelling).exists()):
        pytest.skip("no 8.3 short name available on this machine")

    raw = os.pathsep.join([short, long_spelling])

    report = inspect_path(raw)
    plan = clean_path_entries(raw)

    assert report.duplicates == [long_spelling]
    assert plan.removed_duplicates == [long_spelling]
