# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ledbadge.core import storage
from ledbadge.core.model import GREEN, RED


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    from ledbadge.ui import main_window
    monkeypatch.setattr(main_window, "user_data_dir", lambda: str(tmp_path))
    w = main_window.MainWindow()
    w.show()
    yield w
    w.close()


def test_typing_renders(win):
    win.text.setPlainText("ABC")
    m = win.project.messages[0]
    assert m.text == "ABC" and m.bitmap.used_width() > 10
    assert "ABC" in win.msg_list.item(0).text()


def test_switch_message_and_options(win):
    win.msg_list.setCurrentRow(3)
    assert win.current == 3
    win.text.setPlainText("Hi")
    assert win.project.messages[3].enabled
    win.mode.setCurrentIndex(4)
    win.speed.setValue(7)
    win.flash.setChecked(True)
    m = win.project.messages[3]
    assert (m.mode, m.speed, m.flash) == (4, 7, True)
    win.msg_list.setCurrentRow(0)
    assert win.mode.currentIndex() == win.project.messages[0].mode


def test_draw_marks_manual(win):
    win.text.setPlainText("")
    ed = win.editor
    QTest.mouseClick(ed, Qt.LeftButton, pos=QPoint(ed.cell * 3 + 2, ed.cell * 2 + 2))
    m = win.project.messages[0]
    assert m.manual_draw and m.bitmap.get(3, 2) == RED
    win.text.setPlainText("XYZ")          # text does not overwrite a drawing
    assert m.bitmap.used_width() == 4
    win.redraw_from_text()
    assert not m.manual_draw and m.bitmap.used_width() > 10


def test_color_mode_runs(win):
    win.project.color = True
    win._apply_project_to_ui()
    win.text.clear()
    win.set_draw_color(GREEN)
    win.text.insertPlainText("Go")
    m = win.project.messages[0]
    assert m.runs and m.runs[-1][1] == GREEN
    assert any(c == GREEN for c in m.bitmap.px)


def test_height_change_and_save(win, tmp_path):
    win.text.setPlainText("Save me")
    win.project.set_height(16)
    win._rerender_all()
    win._apply_project_to_ui()
    assert win.project.messages[0].bitmap.height == 16
    path = str(tmp_path / "p.ledbadge")
    win.path = path
    assert win.file_save()
    p = storage.load_project(path)
    assert p.height == 16 and p.messages[0].text == "Save me"
    out = tmp_path / "x.led"
    storage.export_led(p, str(out))
    assert out.read_bytes()[:4] == b"wang"


def test_preview_runs(win):
    win.toggle_play()
    for _ in range(50):
        win.preview._step()
    win.toggle_play()
    assert win.preview.frame is not None


def test_screenshot(win, tmp_path):
    win.resize(1200, 860)
    win.text.setPlainText("Hello ~0 badge")
    win.preview._step()
    img = win.grab()
    out = os.environ.get("LEDBADGE_SCREENSHOT")
    if out:
        img.save(out)
    assert not img.isNull()


def test_about_dialog(win):
    from ledbadge.ui.about_dialog import AboutDialog
    from PySide6.QtWidgets import QPlainTextEdit, QTabWidget
    d = AboutDialog(win)
    tabs = d.findChild(QTabWidget)
    assert tabs.count() == 3
    lic = tabs.widget(1)
    assert isinstance(lic, QPlainTextEdit) and "GNU GENERAL PUBLIC LICENSE" in lic.toPlainText()
    out = os.environ.get("LEDBADGE_ABOUT_SHOT")
    if out:
        d.show()
        d.grab().save(out)


def test_settings_presets(win):
    from ledbadge.ui.settings_dialog import SettingsDialog
    d = SettingsDialog(win.project, "", win)
    assert d.preset.currentIndex() == 0            # default project is the LaskaKit badge
    d.preset.setCurrentIndex(6)                     # 16 rows, colour
    assert (d.rows.value(), d.color.isChecked(), d.preset.currentIndex()) == (16, True, 6)
    d.preset.setCurrentIndex(0)
    assert (d.rows.value(), d.color.isChecked(), d.cols_spin.value()) == (11, False, 46)
