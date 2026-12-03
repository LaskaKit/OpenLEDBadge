# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Approximate on-screen simulation of the badge's display modes."""

from __future__ import annotations

from .model import RED, WHITE, Bitmap, Message

_SCROLL_SPEEDS = [10, 15, 20, 25, 30, 35, 40, 45]


def tick_interval_ms(msg: Message) -> int:
    s = max(1, min(8, msg.speed))
    if msg.mode in (0, 1):
        return max(15, 1500 // _SCROLL_SPEEDS[s - 1])
    return max(20, 300 // s)


class Simulator:
    """Produces successive frames (lists of bytearray rows of colour indices)."""

    def __init__(self, bitmap: Bitmap, msg: Message, width: int, frame_width: int = 48):
        self.bm = bitmap
        self.msg = msg
        self.w = max(8, width)
        self.h = bitmap.height
        self.frame_width = frame_width
        self.content_w = bitmap.padded_width()
        self.interval = tick_interval_ms(msg)
        self.tick = 0
        self._gen = self._frames()

    # ---- helpers -------------------------------------------------------------
    def _blank(self):
        return [bytearray(self.w) for _ in range(self.h)]

    def _pages(self, step: int | None = None):
        step = step or self.w
        if self.content_w == 0:
            return [0]
        return list(range(0, self.content_w, step))

    def _page(self, start: int, center: bool = True):
        f = self._blank()
        seg = min(self.w, max(0, self.content_w - start))
        pad = (self.w - seg) // 2 if center and seg < self.w else 0
        for y in range(self.h):
            row = f[y]
            for x in range(seg):
                row[pad + x] = self.bm.get(start + x, y)
        return f

    def _hold_ticks(self, ms: int = 1500) -> int:
        return max(1, ms // self.interval)

    # ---- mode generators -----------------------------------------------------
    def _frames(self):
        mode = self.msg.mode
        while True:
            if mode == 0:
                yield from self._scroll(left=True)
            elif mode == 1:
                yield from self._scroll(left=False)
            elif mode in (2, 3):
                yield from self._vertical(up=(mode == 2))
            elif mode == 5:
                yield from self._animation()
            elif mode == 6:
                yield from self._drop()
            elif mode == 7:
                yield from self._curtain()
            elif mode == 8:
                yield from self._laser()
            else:
                yield from self._still()

    def _scroll(self, left: bool):
        total = self.content_w + self.w
        for t in range(total + 1):
            off = (t - self.w) if left else (self.content_w - t)
            f = self._blank()
            for y in range(self.h):
                row = f[y]
                for x in range(self.w):
                    row[x] = self.bm.get(off + x, y) if 0 <= off + x < self.content_w else 0
            yield f

    def _vertical(self, up: bool):
        for start in self._pages():
            page = self._page(start)
            for t in range(self.h + 1):
                f = self._blank()
                shift = self.h - t
                for y in range(self.h):
                    src = y + shift if up else y - shift
                    if 0 <= src < self.h:
                        f[y][:] = page[src]
                yield f
            for _ in range(self._hold_ticks()):
                yield page

    def _still(self):
        for start in self._pages():
            page = self._page(start)
            for _ in range(self._hold_ticks(2000)):
                yield page

    def _animation(self):
        for start in self._pages(self.frame_width):
            page = self._page(start, center=False)
            for _ in range(2):
                yield page

    def _drop(self):
        for start in self._pages():
            page = self._page(start)
            settled = self._blank()
            for row in range(self.h - 1, -1, -1):
                for fall in range(row + 1):
                    f = [bytearray(r) for r in settled]
                    f[fall][:] = bytes(a or b for a, b in zip(f[fall], page[row]))
                    yield f
                settled[row][:] = page[row]
            for _ in range(self._hold_ticks()):
                yield settled

    def _curtain(self):
        for start in self._pages():
            page = self._page(start)
            half = (self.w + 1) // 2
            for t in range(half + 1):
                f = self._blank()
                lo, hi = half - t, self.w - half + t
                for y in range(self.h):
                    f[y][lo:hi] = page[y][lo:hi]
                yield f
            for _ in range(self._hold_ticks()):
                yield page

    def _laser(self):
        for start in self._pages():
            page = self._page(start)
            for c in range(self.w):
                f = self._blank()
                for y in range(self.h):
                    f[y][:c] = page[y][:c]
                    if page[y][c]:
                        for x in range(c, self.w):
                            f[y][x] = page[y][c]
                yield f
            for _ in range(self._hold_ticks()):
                yield page

    # ---- public --------------------------------------------------------------
    def static_frame(self):
        """The first screenful, left-aligned, for showing while not animating."""
        return self._page(0, center=False)

    def next_frame(self):
        f = next(self._gen)
        self.tick += 1
        elapsed = self.tick * self.interval
        if self.msg.flash and (elapsed // 400) % 2 == 1:
            f = self._blank()
        if self.msg.border:
            f = [bytearray(r) for r in f]
            perim = [(x, 0) for x in range(self.w)] + \
                [(self.w - 1, y) for y in range(1, self.h)] + \
                [(x, self.h - 1) for x in range(self.w - 2, -1, -1)] + \
                [(0, y) for y in range(self.h - 2, 0, -1)]
            phase = elapsed // 100
            for i, (x, y) in enumerate(perim):
                if (i + phase) % 4 < 2:
                    f[y][x] = WHITE if f[y][x] == 0 else f[y][x]
        return f


__all__ = ["Simulator", "tick_interval_ms", "RED"]
