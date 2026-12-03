# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pixel editor and animated badge preview."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..core.animation import Simulator
from ..core.model import COLOR_RGB, MAX_WIDTH, RED, Bitmap, Message

OFF_COLOR = QColor(45, 45, 45)
MONO_ON = QColor(255, 45, 35)
BACKGROUND = QColor(12, 12, 12)


def led_color(c: int, color_badge: bool) -> QColor:
    if not c:
        return OFF_COLOR
    if not color_badge:
        return MONO_ON
    return QColor(*COLOR_RGB[c])


def draw_led(p: QPainter, rect: QRect, color: QColor, round_dots: bool) -> None:
    inner = rect.adjusted(1, 1, -1, -1) if rect.width() > 4 else rect
    if round_dots:
        p.setBrush(color)
        p.setPen(Qt.NoPen)
        p.drawEllipse(inner)
    else:
        p.fillRect(inner, color)


class PixelEditor(QWidget):
    """Zoomable grid editor. Left button draws, right button erases."""

    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bitmap = Bitmap(11)
        self.color_badge = False
        self.draw_color = RED
        self.cell = 14
        self.grid = True
        self.round_dots = True
        self.badge_width = 44
        self._last = None
        self._erase = False
        self.setMouseTracking(False)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setCursor(Qt.CrossCursor)

    # --- configuration -----------------------------------------------------
    def set_bitmap(self, bm: Bitmap):
        self.bitmap = bm
        self._resize()
        self.update()

    def configure(self, color_badge: bool, grid: bool, round_dots: bool, badge_width: int):
        self.color_badge, self.grid, self.round_dots = color_badge, grid, round_dots
        self.badge_width = badge_width
        self._resize()
        self.update()

    def columns(self) -> int:
        return min(MAX_WIDTH, max(self.bitmap.padded_width() + 32, self.badge_width + 8, 64))

    def _resize(self):
        self.setFixedSize(self.columns() * self.cell + 1, self.bitmap.height * self.cell + 1)

    def zoom(self, delta: int):
        self.cell = max(4, min(32, self.cell + delta))
        self._resize()
        self.update()

    # --- painting ----------------------------------------------------------
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, self.round_dots)
        r = ev.rect()
        p.fillRect(r, BACKGROUND)
        c = self.cell
        x0, x1 = max(0, r.left() // c), min(self.columns(), r.right() // c + 1)
        for y in range(self.bitmap.height):
            for x in range(x0, x1):
                draw_led(p, QRect(x * c, y * c, c, c), led_color(self.bitmap.get(x, y), self.color_badge),
                         self.round_dots)
        if self.grid and c >= 6:
            p.setPen(QPen(QColor(70, 70, 70), 1))
            for x in range(x0, x1 + 1):
                if x % 8 == 0:
                    p.drawLine(x * c, 0, x * c, self.height())
        p.setPen(QPen(QColor(90, 160, 255), 2, Qt.DashLine))
        bx = self.badge_width * c
        p.drawLine(bx, 0, bx, self.height())
        p.end()

    # --- mouse -------------------------------------------------------------
    def _cell_at(self, pos: QPoint):
        return pos.x() // self.cell, pos.y() // self.cell

    def _paint_cell(self, x, y):
        if 0 <= y < self.bitmap.height and 0 <= x < MAX_WIDTH:
            new = 0 if self._erase else self.draw_color
            if self.bitmap.get(x, y) != new:
                self.bitmap.set(x, y, new)
                return True
        return False

    def _apply(self, pos: QPoint):
        x, y = self._cell_at(pos)
        changed = False
        if self._last is None:
            changed = self._paint_cell(x, y)
        else:
            lx, ly = self._last
            steps = max(abs(x - lx), abs(y - ly), 1)
            for i in range(1, steps + 1):
                changed |= self._paint_cell(lx + (x - lx) * i // steps, ly + (y - ly) * i // steps)
        self._last = (x, y)
        if changed:
            self._resize()
            self.update()
            self.edited.emit()

    def mousePressEvent(self, ev):
        if ev.button() in (Qt.LeftButton, Qt.RightButton):
            self._erase = ev.button() == Qt.RightButton
            self._last = None
            self._apply(ev.position().toPoint())

    def mouseMoveEvent(self, ev):
        if ev.buttons() & (Qt.LeftButton | Qt.RightButton):
            self._apply(ev.position().toPoint())

    def mouseReleaseEvent(self, ev):
        self._last = None

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.ControlModifier:
            self.zoom(1 if ev.angleDelta().y() > 0 else -1)
            ev.accept()
        else:
            ev.ignore()


class PreviewWidget(QWidget):
    """Shows an approximate simulation of how the badge will display a message."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sim: Simulator | None = None
        self.frame = None
        self.color_badge = False
        self.round_dots = True
        self.badge_width = 44
        self.height_rows = 11
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._update_height()

    def sizeHint(self):
        return QSize(600, self.minimumHeight())

    def _cell(self):
        return max(3, min(14, (self.width() - 16) // max(1, self.badge_width)))

    def _update_height(self):
        self.setMinimumHeight(self.height_rows * 14 + 16)
        self.setMaximumHeight(self.height_rows * 14 + 16)

    def set_source(self, bitmap: Bitmap, msg: Message, badge_width: int, color_badge: bool,
                   round_dots: bool):
        self.badge_width = badge_width
        self.color_badge = color_badge
        self.round_dots = round_dots
        self.height_rows = bitmap.height
        self._update_height()
        self.sim = Simulator(bitmap.copy(), msg, badge_width)
        self.frame = None
        running = self.timer.isActive()
        self.timer.setInterval(self.sim.interval)
        if running:
            self.timer.start()
            self._step()
        else:
            self.frame = self.sim.static_frame()
            self.update()

    def play(self):
        if self.sim:
            self.timer.start(self.sim.interval)

    def stop(self):
        self.timer.stop()

    def is_playing(self) -> bool:
        return self.timer.isActive()

    def _step(self):
        if self.sim:
            self.frame = self.sim.next_frame()
            self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, self.round_dots)
        p.fillRect(self.rect(), QColor(30, 30, 30))
        c = self._cell()
        w, h = self.badge_width * c, self.height_rows * c
        ox, oy = (self.width() - w) // 2, (self.height() - h) // 2
        p.fillRect(QRect(ox - 4, oy - 4, w + 8, h + 8), BACKGROUND)
        if self.frame:
            for y, row in enumerate(self.frame):
                for x, v in enumerate(row):
                    draw_led(p, QRect(ox + x * c, oy + y * c, c, c), led_color(v, self.color_badge),
                             self.round_dots)
        p.end()
