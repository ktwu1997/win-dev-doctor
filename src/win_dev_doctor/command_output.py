"""Decode output from Windows diagnostics without assuming English text."""

from __future__ import annotations

import codecs
import locale
import os


def decode_command_output(raw: bytes) -> str:
    """Accept UTF BOMs, BOM-less UTF-16 output, and legacy console text."""
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16", errors="replace")
    if b"\x00" in raw:
        even_nuls = raw[::2].count(0)
        odd_nuls = raw[1::2].count(0)
        if even_nuls != odd_nuls:
            return raw.decode("utf-16-le" if odd_nuls > even_nuls else "utf-16-be", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        encoding = "oem" if os.name == "nt" else locale.getpreferredencoding(False)
        return raw.decode(encoding, errors="replace")
