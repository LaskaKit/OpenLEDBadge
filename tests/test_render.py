# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication

from ledbadge.core import render
from ledbadge.core.animation import Simulator
from ledbadge.core.fontlib import FontLibrary
from ledbadge.core.model import RED, Message

FONT_DIR = os.environ.get("LEDBADGE_TEST_FONTLIB", "")


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


def test_tokenize():
    assert list(render.tokenize("a~1b~~c~z")) == [
        ("text", "a"), ("icon", "1"), ("text", "b~c~z")]


def test_system_font_render():
    m = Message(runs=[["HELLO", RED]], font_mode="system", font_size=11)
    bm = render.render_message(m, 11, None)
    assert bm.used_width() > 20
    assert all(c in (0, RED) for c in bm.px)


def test_icon_render():
    m = Message(runs=[["~0", RED]], font_mode="system")
    bm = render.render_message(m, 12, None)
    assert bm.used_width() == 12


@pytest.mark.skipif(not os.path.isdir(FONT_DIR), reason="vendor font library not available")
def test_bitmap_fonts():
    lib = FontLibrary(FONT_DIR)
    assert lib.available and lib.supports_height(11) and lib.supports_height(16)
    m = Message(runs=[["AB中한あ", RED]], font_mode="bitmap")
    bm = render.render_message(m, 12, lib)
    # 2 ASCII glyphs (8) + 3 CJK glyphs (12)
    assert bm.used_width() <= 8 * 2 + 12 * 3
    assert bm.used_width() > 8 * 2 + 12 * 2
    for ch in "中한あ學":
        assert lib.glyph(ch, 16) is not None, ch


def test_image_roundtrip(tmp_path):
    img = QImage(20, 30, QImage.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    for y in range(30):
        for x in (3, 4, 5):
            img.setPixel(x, y, QColor(255, 255, 255).rgb())
    path = str(tmp_path / "a.png")
    img.save(path)
    bm = render.load_image(path, 11, False, scale_to_fit=False)
    assert bm.used_width() == 6
    bm2 = render.load_image(path, 11, False, scale_to_fit=True)
    assert 0 < bm2.used_width() <= 8


@pytest.mark.parametrize("mode", range(9))
def test_simulator_modes(mode):
    m = Message(runs=[["~0~1", RED]], font_mode="system", mode=mode, flash=True, border=True)
    bm = render.render_message(m, 11, None)
    sim = Simulator(bm, m, 44)
    for _ in range(300):
        f = sim.next_frame()
        assert len(f) == 11 and all(len(r) == 44 for r in f)
