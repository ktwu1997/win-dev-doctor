"""One definition of "the same PATH entry" shared by the report and the fixer."""

from __future__ import annotations

import os

PathKey = tuple[str, int, int] | tuple[str, str]


def _name_key(expanded: str) -> tuple[str, str]:
    """Fold case, separators, relative spelling, and trailing separators into one name."""
    return "name", os.path.normcase(os.path.abspath(expanded))


def path_key(entry: str, info: os.stat_result | None = None) -> PathKey:
    """Identify a PATH entry by its filesystem object, falling back to its name.

    Comparing ``st_dev``/``st_ino`` catches the spellings that string folding cannot:
    ``C:/Tools`` vs ``C:\\Tools\\``, different letter case, and 8.3 short names such as
    ``C:\\PROGRA~1`` vs ``C:\\Program Files`` all resolve to the same directory object.
    Entries that do not exist fall back to a normalized name.
    """
    expanded = os.path.expandvars(entry)
    if info is None:
        try:
            info = os.stat(expanded)
        except OSError:
            return _name_key(expanded)
    if info.st_ino:
        return "object", info.st_dev, info.st_ino
    # Filesystems without inode numbers (FAT32, some network shares) still fold names.
    return "name", os.path.normcase(os.path.realpath(expanded))
