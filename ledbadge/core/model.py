# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Data model: the project, its 8 messages and their pixel bitmaps."""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_WIDTH = 4096          # pixels per message (512 column groups of 8)
MAX_GROUPS_TOTAL = 2560   # column groups the badge accepts across all messages
MESSAGE_COUNT = 8
MIN_HEIGHT = 7
MAX_HEIGHT = 16

# Colour indices are 3-bit RGB: bit 2 = red, bit 1 = green, bit 0 = blue.
BLACK, BLUE, GREEN, CYAN, RED, MAGENTA, YELLOW, WHITE = range(8)
COLOR_NAMES = {
    RED: "Red", GREEN: "Green", BLUE: "Blue", YELLOW: "Yellow",
    MAGENTA: "Magenta", CYAN: "Cyan", WHITE: "White",
}
COLOR_RGB = {
    BLACK: (0, 0, 0), BLUE: (0, 0, 255), GREEN: (0, 255, 0), CYAN: (0, 255, 255),
    RED: (255, 0, 0), MAGENTA: (255, 0, 255), YELLOW: (255, 255, 0), WHITE: (255, 255, 255),
}

MODE_NAMES = [
    "Scroll left", "Scroll right", "Scroll up", "Scroll down", "Still",
    "Animation", "Drop / pile up", "Curtain", "Laser",
]
BRIGHTNESS_NAMES = ["100%", "75%", "50%", "25%"]


class Bitmap:
    """A message bitmap: `height` rows by up to MAX_WIDTH columns of colour indices."""

    def __init__(self, height: int):
        self.height = height
        self.px = bytearray(height * MAX_WIDTH)

    def copy(self) -> "Bitmap":
        b = Bitmap(self.height)
        b.px[:] = self.px
        return b

    def get(self, x: int, y: int) -> int:
        if 0 <= x < MAX_WIDTH and 0 <= y < self.height:
            return self.px[y * MAX_WIDTH + x]
        return 0

    def set(self, x: int, y: int, c: int) -> None:
        if 0 <= x < MAX_WIDTH and 0 <= y < self.height:
            self.px[y * MAX_WIDTH + x] = c & 7

    def clear(self) -> None:
        self.px[:] = bytes(len(self.px))

    def used_width(self) -> int:
        """Rightmost lit column + 1 (0 when empty)."""
        best = 0
        for y in range(self.height):
            row = self.px[y * MAX_WIDTH:(y + 1) * MAX_WIDTH]
            stripped = row.rstrip(b"\x00")
            if len(stripped) > best:
                best = len(stripped)
        return best

    def padded_width(self) -> int:
        """Width rounded up to whole 8-column groups, as sent to the badge."""
        return (self.used_width() + 7) // 8 * 8

    def resized(self, height: int) -> "Bitmap":
        b = Bitmap(height)
        for y in range(min(height, self.height)):
            b.px[y * MAX_WIDTH:(y + 1) * MAX_WIDTH] = self.px[y * MAX_WIDTH:(y + 1) * MAX_WIDTH]
        return b

    def invert(self, on_color: int = WHITE) -> None:
        w = max(self.padded_width(), 8)
        for y in range(self.height):
            for x in range(w):
                i = y * MAX_WIDTH + x
                self.px[i] = 0 if self.px[i] else on_color

    def to_rows(self) -> list[str]:
        w = self.used_width()
        return ["".join("0123456789"[self.px[y * MAX_WIDTH + x]] for x in range(w))
                for y in range(self.height)]

    @classmethod
    def from_rows(cls, height: int, rows: list[str]) -> "Bitmap":
        b = cls(height)
        for y, row in enumerate(rows[:height]):
            for x, ch in enumerate(row[:MAX_WIDTH]):
                if ch != "0":
                    b.px[y * MAX_WIDTH + x] = int(ch) & 7
        return b


@dataclass
class Message:
    enabled: bool = False
    # Text as colour runs: [[text, colour_index], ...]. Mono badges ignore the colour.
    runs: list = field(default_factory=list)
    font_mode: str = "bitmap"          # "bitmap" (badge font library) or "system"
    font_family: str = ""
    font_size: int = 12                # pixels, system font mode
    bold: bool = False
    italic: bool = False
    v_offset: int = 0                  # vertical shift, system font mode (-16..16)
    rotate_cjk: bool = False           # bitmap mode: use the rotated (90 degree) CJK glyphs
    speed: int = 4                     # 1 (slow) .. 8 (fast)
    mode: int = 0                      # index into MODE_NAMES
    flash: bool = False
    border: bool = False
    manual_draw: bool = False          # bitmap was hand-edited or loaded from an image
    bitmap: Bitmap | None = None

    @property
    def text(self) -> str:
        return "".join(r[0] for r in self.runs)

    def set_plain_text(self, text: str, color: int = RED) -> None:
        self.runs = [[text, color]] if text else []


@dataclass
class Project:
    height: int = 11
    color: bool = False
    brightness: int = 0                # index into BRIGHTNESS_NAMES
    preview_width: int = 46            # LaskaKit LED badge: 11 x 46, single colour
    grid: bool = True
    round_dots: bool = True
    address_enabled: bool = False
    address: int = 0
    security_code: int = 0
    messages: list = field(default_factory=list)

    def __post_init__(self):
        while len(self.messages) < MESSAGE_COUNT:
            self.messages.append(Message())
        for m in self.messages:
            if m.bitmap is None or m.bitmap.height != self.height:
                m.bitmap = (m.bitmap.resized(self.height) if m.bitmap else Bitmap(self.height))

    def set_height(self, height: int) -> None:
        self.height = height
        for m in self.messages:
            m.bitmap = m.bitmap.resized(height)

    def group_counts(self) -> list[int]:
        """8-column groups per message as the badge receives them (clamped like the original)."""
        counts, total = [], 0
        for m in self.messages:
            n = m.bitmap.padded_width() // 8 if m.enabled else 0
            n = min(n, MAX_GROUPS_TOTAL - total)
            counts.append(n)
            total += n
        return counts

    def used_columns(self) -> int:
        return sum(m.bitmap.padded_width() for m in self.messages if m.enabled)


def default_project() -> Project:
    p = Project()
    m = p.messages[0]
    m.enabled = True
    m.set_plain_text("Hello!", RED)
    return p
