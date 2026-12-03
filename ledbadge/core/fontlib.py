# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reader for the badge vendor's bitmap font library files.

The files are not bundled. The user points the app at the ``fontlib`` folder
from their copy of the original installer. Layout of the files:

* ``ASC11``/``ASC12``/``ASC16``: 256 glyphs, 8 px wide, one byte per row.
* ``HZK``/``TWK``/``KRK``/``JPK`` + size (11, 12, 16), optional ``V`` suffix
  for the rotated variant: 2 bytes per row, size rows per glyph, indexed by
  double-byte code as ``(lead - 0x81) * 191 + (trail - 0x40)`` in the
  encoding of the library (GBK, Big5, CP949, Shift-JIS).
"""

from __future__ import annotations

import os
import unicodedata

SIZES = (11, 12, 16)
LIBS = {            # library prefix -> codec
    "HZK": "gbk",
    "TWK": "big5",
    "KRK": "cp949",
    "JPK": "shift_jis",
}


def lib_size_for_height(height: int) -> int | None:
    """Which glyph size the badge font uses for a given badge height."""
    if height >= 16:
        return 16
    if height >= 12:
        return 12
    if height == 11:
        return 11
    return None


def _lib_order(ch: str) -> list[str]:
    o = ord(ch)
    if 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F:
        return ["KRK", "HZK", "JPK", "TWK"]
    if 0x3040 <= o <= 0x30FF or 0x31F0 <= o <= 0x31FF:
        return ["JPK", "HZK", "KRK", "TWK"]
    try:
        name = unicodedata.name(ch)
    except ValueError:
        name = ""
    if "CJK" in name:
        return ["HZK", "TWK", "JPK", "KRK"]
    return ["HZK", "JPK", "KRK", "TWK"]


class FontLibrary:
    def __init__(self, folder: str | None = None):
        self.folder = None
        self._files: dict[str, bytes] = {}
        if folder:
            self.load(folder)

    def load(self, folder: str) -> bool:
        self._files.clear()
        self.folder = None
        if not folder or not os.path.isdir(folder):
            return False
        names = {n.upper(): n for n in os.listdir(folder)}
        wanted = [f"ASC{s}" for s in SIZES]
        wanted += [f"{lib}{s}{v}" for lib in LIBS for s in SIZES for v in ("", "V")]
        for key in wanted:
            real = names.get(key)
            if real:
                with open(os.path.join(folder, real), "rb") as fh:
                    self._files[key] = fh.read()
        if not any(k.startswith("ASC") for k in self._files):
            self._files.clear()
            return False
        self.folder = folder
        return True

    @property
    def available(self) -> bool:
        return bool(self._files)

    def supports_height(self, height: int) -> bool:
        s = lib_size_for_height(height)
        return s is not None and f"ASC{s}" in self._files

    def glyph(self, ch: str, height: int, rotated: bool = False):
        """Return (width, rows) for ``ch``, rows as lists of 0/1, or None if not in the library."""
        size = lib_size_for_height(height)
        if size is None:
            return None
        o = ord(ch)
        if o < 128:
            data = self._files.get(f"ASC{size}")
            if not data:
                return None
            rows = []
            for r in range(size):
                byte = data[o * size + r]
                rows.append([(byte >> (7 - i)) & 1 for i in range(8)])
            return 8, rows
        for lib in _lib_order(ch):
            data = self._files.get(f"{lib}{size}{'V' if rotated else ''}") or \
                self._files.get(f"{lib}{size}")
            if not data:
                continue
            try:
                enc = ch.encode(LIBS[lib])
            except UnicodeEncodeError:
                continue
            if len(enc) != 2 or enc[0] < 0x81 or enc[1] < 0x40:
                continue
            idx = (enc[0] - 0x81) * 191 + (enc[1] - 0x40)
            per = size * 2
            start = idx * per
            if start + per > len(data):
                continue
            chunk = data[start:start + per]
            if not any(chunk) and not ch.isspace():
                continue
            rows = []
            for r in range(size):
                word = (chunk[r * 2] << 8) | chunk[r * 2 + 1]
                rows.append([(word >> (15 - i)) & 1 for i in range(size)])
            return size, rows
        return None
