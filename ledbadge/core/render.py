# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Turning message text and images into badge bitmaps (needs a Qt GUI application)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QImageReader, QPainter

from .fontlib import FontLibrary, lib_size_for_height
from .icons import ICON_KEYS, icon_rows
from .model import COLOR_RGB, MAX_WIDTH, RED, Bitmap, Message

FRAME_WIDTH = 48   # spacing of animated GIF frames, as the badge's animation mode expects


def tokenize(text: str):
    """Yield ('text', str) and ('icon', key). '~0'..'~f' are icons, '~~' is a literal tilde."""
    buf = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "~" and i + 1 < len(text):
            nxt = text[i + 1].lower()
            if nxt in ICON_KEYS:
                if buf:
                    yield "text", "".join(buf)
                    buf = []
                yield "icon", nxt
                i += 2
                continue
            if nxt == "~":
                buf.append("~")
                i += 2
                continue
        if c not in "\r\n":
            buf.append(c)
        i += 1
    if buf:
        yield "text", "".join(buf)


def _qfont(family: str, pixel_size: int, bold: bool, italic: bool) -> QFont:
    f = QFont(family) if family else QFont()
    f.setPixelSize(max(1, pixel_size))
    f.setBold(bold)
    f.setItalic(italic)
    f.setStyleStrategy(QFont.StyleStrategy(QFont.NoAntialias | QFont.PreferBitmap))
    f.setHintingPreference(QFont.PreferFullHinting)
    return f


def _render_qt_text(text: str, font: QFont, height: int, y_shift: int):
    """Render text with a system font. Returns (advance, list of (x, y)) of lit pixels."""
    fm = QFontMetrics(font)
    adv = fm.horizontalAdvance(text)
    w = max(1, adv + fm.maxWidth() // 2 + 4)
    img = QImage(w, height, QImage.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, False)
    p.setRenderHint(QPainter.TextAntialiasing, False)
    p.setFont(font)
    p.setPen(QColor(255, 255, 255))
    p.drawText(0, fm.ascent() + y_shift, text)
    p.end()
    pts = []
    for y in range(height):
        for x in range(w):
            if QColor(img.pixel(x, y)).red() > 128:
                pts.append((x, y))
    return adv, pts


def render_message(msg: Message, height: int, fontlib: FontLibrary | None) -> Bitmap:
    bm = Bitmap(height)
    x = 0
    use_lib = (msg.font_mode == "bitmap" and fontlib is not None
               and fontlib.available and fontlib.supports_height(height))
    lib_size = lib_size_for_height(height) or height
    sys_font = _qfont(msg.font_family, msg.font_size, msg.bold, msg.italic)
    fallback_font = _qfont(msg.font_family, lib_size, False, False)
    y_shift = 0 if use_lib else msg.v_offset

    def blit(rows, x0, y0, color):
        for ry, row in enumerate(rows):
            for rx, v in enumerate(row):
                if v:
                    bm.set(x0 + rx, y0 + ry, color)

    for text, color in msg.runs:
        color = color or RED
        for kind, val in tokenize(text):
            if x >= MAX_WIDTH:
                return bm
            if kind == "icon":
                rows = icon_rows(val, height)
                blit(rows, x, y_shift, color)
                x += height + 1
                continue
            if use_lib:
                for ch in val:
                    g = fontlib.glyph(ch, height, msg.rotate_cjk)
                    if g is not None:
                        w, rows = g
                        blit(rows, x, 0, color)
                        x += w
                    else:
                        adv, pts = _render_qt_text(ch, fallback_font, height, 0)
                        for px, py in pts:
                            bm.set(x + px, py, color)
                        x += adv
            else:
                adv, pts = _render_qt_text(val, sys_font, height, y_shift)
                for px, py in pts:
                    bm.set(x + px, py, color)
                x += adv
    return bm


def _rgb_to_index(r: int, g: int, b: int, color: bool, mono_on: int) -> int:
    if color:
        return (4 if r > 127 else 0) | (2 if g > 127 else 0) | (1 if b > 127 else 0)
    return mono_on if (r > 128 and g > 128 and b > 128) else 0


def _blit_image(bm: Bitmap, img: QImage, x0: int, color: bool, mono_on: int, invert: bool):
    img = img.convertToFormat(QImage.Format_ARGB32)
    for y in range(min(img.height(), bm.height)):
        for x in range(img.width()):
            if x0 + x >= MAX_WIDTH:
                break
            c = QColor.fromRgba(img.pixel(x, y))
            a = c.alpha() / 255.0
            r, g, b = int(c.red() * a), int(c.green() * a), int(c.blue() * a)
            if invert:
                r, g, b = 255 - r, 255 - g, 255 - b
            idx = _rgb_to_index(r, g, b, color, mono_on)
            if idx:
                bm.set(x0 + x, y, idx)


def load_image(path: str, height: int, color: bool, scale_to_fit: bool,
               invert: bool = False, mono_on: int = RED) -> Bitmap:
    """Load a picture (animated GIFs become 48-column frames side by side)."""
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    frames = []
    while True:
        img = reader.read()
        if img.isNull():
            break
        frames.append(img)
        if not reader.supportsAnimation() or reader.imageCount() <= 1:
            break
        if len(frames) >= reader.imageCount():
            break
    if not frames:
        raise ValueError(reader.errorString() or "Could not read image")
    bm = Bitmap(height)

    def prep(img: QImage) -> QImage:
        if scale_to_fit and img.height() != height:
            return img.scaledToHeight(height, Qt.SmoothTransformation)
        return img

    if len(frames) == 1:
        _blit_image(bm, prep(frames[0]), 0, color, mono_on, invert)
    else:
        x = 0
        for f in frames:
            f = prep(f)
            _blit_image(bm, f, x, color, mono_on, invert)
            step = FRAME_WIDTH if f.width() <= FRAME_WIDTH else (f.width() + 7) // 8 * 8
            x += step
    return bm


def bitmap_to_image(bm: Bitmap, color: bool, mono_rgb=(255, 255, 255)) -> QImage:
    w = max(bm.padded_width(), 8)
    img = QImage(w, bm.height, QImage.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    for y in range(bm.height):
        for x in range(w):
            c = bm.get(x, y)
            if c:
                rgb = COLOR_RGB[c] if color else mono_rgb
                img.setPixel(x, y, QColor(*rgb).rgb())
    return img
