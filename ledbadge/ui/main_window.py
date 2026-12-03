# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Main application window."""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QObject, QUrl, QSettings, QStandardPaths, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QIcon, QImage, QKeySequence, QPixmap, QTextCharFormat)
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFontComboBox, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QMessageBox, QProgressBar, QPushButton, QRadioButton, QScrollArea,
                               QSpinBox, QSplitter, QTextEdit, QToolButton, QVBoxLayout,
                               QWidget)

from .. import APP_NAME, PRODUCT_URL, WEBSITE_URL, resource_path
from ..core import protocol, render, storage, transport
from ..core.fontlib import FontLibrary
from ..core.icons import ICON_KEYS, ICON_NAMES, icon_rows
from ..core.model import (BLUE, BRIGHTNESS_NAMES, COLOR_NAMES, COLOR_RGB, CYAN, GREEN, MAGENTA,
                          MAX_GROUPS_TOTAL, MAX_WIDTH, MODE_NAMES, RED, WHITE, YELLOW, Message,
                          Project, default_project)
from .about_dialog import AboutDialog
from .settings_dialog import SettingsDialog
from .widgets import PixelEditor, PreviewWidget

PALETTE_ORDER = [RED, GREEN, BLUE, YELLOW, MAGENTA, CYAN, WHITE]


# --------------------------------------------------------------------------- helpers
def app_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def user_data_dir() -> str:
    """Portable: a 'userdata' folder next to the app when writable, else the user's data dir."""
    cand = os.path.join(app_base_dir(), "userdata")
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        cand = ""   # never write inside a signed .app bundle
    try:
        if not cand:
            raise OSError("no portable folder")
        os.makedirs(cand, exist_ok=True)
        probe = os.path.join(cand, ".write_test")
        with open(probe, "w") as fh:
            fh.write("")
        os.remove(probe)
        return cand
    except OSError:
        d = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
        os.makedirs(d, exist_ok=True)
        return d


def qcolor_to_index(c: QColor) -> int:
    idx = (4 if c.red() > 127 else 0) | (2 if c.green() > 127 else 0) | (1 if c.blue() > 127 else 0)
    return idx or WHITE


def icon_pixmap(key: str, color=(255, 60, 40), scale: int = 2) -> QPixmap:
    rows = icon_rows(key, 12)
    img = QImage(12 * scale, 12 * scale, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    for y, row in enumerate(rows):
        for x, v in enumerate(row):
            if v:
                for dy in range(scale):
                    for dx in range(scale):
                        img.setPixel(x * scale + dx, y * scale + dy, QColor(*color).rgba())
    return QPixmap.fromImage(img)


class SendWorker(QObject):
    progress = Signal(int, int)
    finished = Signal(str)   # empty string on success, error text otherwise

    def __init__(self, device, project, address_mode, address):
        super().__init__()
        self.device, self.project = device, project
        self.address_mode, self.address = address_mode, address

    def run(self):
        try:
            transport.send(self.device, self.project, self.address_mode, self.address,
                           progress=lambda d, t: self.progress.emit(d, t))
            self.finished.emit("")
        except Exception as e:  # report every failure to the UI
            self.finished.emit(str(e))


class ImageOptionsDialog(QDialog):
    def __init__(self, taller: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Image options")
        lay = QVBoxLayout(self)
        self.scale = QCheckBox("Scale to the badge height")
        self.scale.setChecked(taller)
        self.invert = QCheckBox("Invert (for dark drawings on a light background)")
        lay.addWidget(self.scale)
        lay.addWidget(self.invert)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


# --------------------------------------------------------------------------- window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.data_dir = user_data_dir()
        self.settings = QSettings(os.path.join(self.data_dir, "settings.ini"), QSettings.IniFormat)
        self.session_path = os.path.join(self.data_dir, "session" + storage.PROJECT_SUFFIX)
        self.fontlib = FontLibrary()
        self._load_fontlib(self.settings.value("fontlib_dir", self._default_font_dir()))
        self.project: Project = self._load_session()
        self.path: str | None = self.settings.value("last_project", None) or None
        self.dirty = False
        self.current = 0
        self._loading = False
        self._thread = None
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(200)
        self._preview_timer.timeout.connect(self._refresh_preview)

        self.setWindowTitle(APP_NAME)
        self._build_menus()
        self._build_ui()
        self._apply_project_to_ui()
        self.refresh_devices()
        geo = self.settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        else:
            self.resize(1150, 820)

    # ----------------------------------------------------------------- setup
    def _default_font_dir(self) -> str:
        d = os.path.join(app_base_dir(), "fontlib")
        return d if os.path.isdir(d) else ""

    def _load_fontlib(self, folder):
        self.fontlib.load(folder or "")

    def _load_session(self) -> Project:
        if os.path.exists(self.session_path):
            try:
                return storage.load_project(self.session_path)
            except Exception:
                pass
        p = default_project()
        for m in p.messages:
            m.font_size = p.height
            m.font_mode = "bitmap" if self.fontlib.supports_height(p.height) else "system"
        m0 = p.messages[0]
        m0.bitmap = render.render_message(m0, p.height, self.fontlib)
        return p

    def _build_menus(self):
        mb = self.menuBar()
        fm = mb.addMenu("&File")
        self._act(fm, "&New", self.file_new, QKeySequence.New)
        self._act(fm, "&Open...", self.file_open, QKeySequence.Open)
        self._act(fm, "&Save", self.file_save, QKeySequence.Save)
        self._act(fm, "Save &As...", self.file_save_as, QKeySequence.SaveAs)
        fm.addSeparator()
        self._act(fm, "&Export .led file...", self.export_led)
        fm.addSeparator()
        self._act(fm, "&Quit", self.close, QKeySequence.Quit)
        bm = mb.addMenu("&Badge")
        self._act(bm, "&Send to badge", self.send, "Ctrl+Return")
        self._act(bm, "&Refresh devices", self.refresh_devices, "F5")
        bm.addSeparator()
        self._act(bm, "Se&ttings...", self.open_settings, "Ctrl+,")
        hm = mb.addMenu("&Help")
        self._act(hm, "&Tips", self.show_tips, QKeySequence.HelpContents)
        hm.addSeparator()
        self._act(hm, "LaskaKit &website", lambda: QDesktopServices.openUrl(QUrl(WEBSITE_URL)))
        self._act(hm, "LED badge &product page", lambda: QDesktopServices.openUrl(QUrl(PRODUCT_URL)))
        hm.addSeparator()
        self._act(hm, "&About", self.show_about)

    def _act(self, menu, text, slot, shortcut=None):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(slot)
        menu.addAction(a)
        return a

    def _build_ui(self):
        root = QWidget()
        outer = QVBoxLayout(root)
        split = QSplitter(Qt.Horizontal)
        outer.addWidget(split, 1)

        # message list
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(QLabel("Messages (tick to send)"))
        self.msg_list = QListWidget()
        for i in range(8):
            it = QListWidgetItem()
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            self.msg_list.addItem(it)
        self.msg_list.currentRowChanged.connect(self.select_message)
        self.msg_list.itemChanged.connect(self._list_item_changed)
        lv.addWidget(self.msg_list)
        logo = QLabel()
        pm = QPixmap(resource_path("logo.png"))
        if not pm.isNull():
            logo.setPixmap(pm.scaledToWidth(190, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        logo.setCursor(Qt.PointingHandCursor)
        logo.setToolTip("www.laskakit.cz")
        logo.mousePressEvent = lambda ev: QDesktopServices.openUrl(QUrl(WEBSITE_URL))
        lv.addWidget(logo)
        split.addWidget(left)

        # editor side
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)

        tg = QGroupBox("Text")
        tl = QVBoxLayout(tg)
        self.text = QTextEdit()
        self.text.setAcceptRichText(False)
        self.text.setFixedHeight(64)
        self.text.textChanged.connect(self._text_changed)
        tl.addWidget(self.text)
        pal_row = QHBoxLayout()
        self.palette_label = QLabel("Colour:")
        pal_row.addWidget(self.palette_label)
        self.palette_group = QButtonGroup(self)
        self.palette_buttons = {}
        for ci in PALETTE_ORDER:
            b = QToolButton()
            b.setCheckable(True)
            b.setToolTip(COLOR_NAMES[ci])
            b.setFixedSize(26, 22)
            r, g, bl = COLOR_RGB[ci]
            b.setStyleSheet(f"QToolButton{{background: rgb({r},{g},{bl}); border: 2px solid #444;}}"
                            f"QToolButton:checked{{border: 3px solid #39f;}}")
            b.clicked.connect(lambda _=False, c=ci: self.set_draw_color(c))
            self.palette_group.addButton(b)
            self.palette_buttons[ci] = b
            pal_row.addWidget(b)
        pal_row.addSpacing(16)
        pal_row.addWidget(QLabel("Icons:"))
        for k, name in zip(ICON_KEYS, ICON_NAMES):
            b = QToolButton()
            b.setIcon(QIcon(icon_pixmap(k)))
            b.setToolTip(f"{name.replace('_', ' ')} (~{k})")
            b.clicked.connect(lambda _=False, key=k: self.insert_icon(key))
            pal_row.addWidget(b)
        pal_row.addStretch(1)
        tl.addLayout(pal_row)
        rv.addWidget(tg)

        opts = QHBoxLayout()
        fg = QGroupBox("Font")
        ff = QGridLayout(fg)
        self.rb_bitmap = QRadioButton("Badge pixel font")
        self.rb_system = QRadioButton("System font")
        self.rb_bitmap.toggled.connect(self._font_changed)
        self.family = QFontComboBox()
        self.family.currentFontChanged.connect(self._font_changed)
        self.size = QSpinBox()
        self.size.setRange(6, 32)
        self.size.setSuffix(" px")
        self.size.valueChanged.connect(self._font_changed)
        self.bold = QCheckBox("Bold")
        self.italic = QCheckBox("Italic")
        self.bold.toggled.connect(self._font_changed)
        self.italic.toggled.connect(self._font_changed)
        self.offset = QSpinBox()
        self.offset.setRange(-16, 16)
        self.offset.setToolTip("Move the text down (positive) or up (negative).")
        self.offset.valueChanged.connect(self._font_changed)
        self.rotate = QCheckBox("Rotate CJK characters 90 degrees")
        self.rotate.toggled.connect(self._font_changed)
        ff.addWidget(self.rb_bitmap, 0, 0)
        ff.addWidget(self.rotate, 0, 1, 1, 3)
        ff.addWidget(self.rb_system, 1, 0)
        ff.addWidget(self.family, 1, 1, 1, 3)
        ff.addWidget(QLabel("Size"), 2, 0)
        ff.addWidget(self.size, 2, 1)
        ff.addWidget(self.bold, 2, 2)
        ff.addWidget(self.italic, 2, 3)
        ff.addWidget(QLabel("Vertical shift"), 3, 0)
        ff.addWidget(self.offset, 3, 1)
        opts.addWidget(fg, 3)

        dg = QGroupBox("Display")
        df = QFormLayout(dg)
        self.mode = QComboBox()
        self.mode.addItems(MODE_NAMES)
        self.mode.currentIndexChanged.connect(self._display_changed)
        self.speed = QSpinBox()
        self.speed.setRange(1, 8)
        self.speed.setToolTip("1 is slowest, 8 is fastest")
        self.speed.valueChanged.connect(self._display_changed)
        self.flash = QCheckBox("Flash")
        self.border = QCheckBox("Animated border")
        self.flash.toggled.connect(self._display_changed)
        self.border.toggled.connect(self._display_changed)
        df.addRow("Mode", self.mode)
        df.addRow("Speed", self.speed)
        df.addRow(self.flash)
        df.addRow(self.border)
        opts.addWidget(dg, 2)
        rv.addLayout(opts)

        pg = QGroupBox("Pixels (left button draws, right button erases, Ctrl+wheel zooms)")
        pv = QVBoxLayout(pg)
        tb = QHBoxLayout()
        self.redraw_btn = QPushButton("Redraw from text")
        self.redraw_btn.clicked.connect(self.redraw_from_text)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self.clear_pixels)
        inv_btn = QPushButton("Invert")
        inv_btn.clicked.connect(self.invert_pixels)
        load_btn = QPushButton("Load image...")
        load_btn.clicked.connect(self.load_image)
        save_btn = QPushButton("Save image...")
        save_btn.clicked.connect(self.save_image)
        zin, zout = QToolButton(), QToolButton()
        zin.setText("+")
        zout.setText("-")
        zin.clicked.connect(lambda: self.editor.zoom(2))
        zout.clicked.connect(lambda: self.editor.zoom(-2))
        for w in (self.redraw_btn, clear_btn, inv_btn, load_btn, save_btn):
            tb.addWidget(w)
        tb.addStretch(1)
        self.width_label = QLabel()
        tb.addWidget(self.width_label)
        tb.addWidget(zout)
        tb.addWidget(zin)
        pv.addLayout(tb)
        self.manual_label = QLabel("Hand-edited: changing the text will not redraw it. "
                                   "Use 'Redraw from text' to start over from the text.")
        self.manual_label.setStyleSheet("color: #c80;")
        pv.addWidget(self.manual_label)
        self.editor = PixelEditor()
        self.editor.edited.connect(self._pixels_edited)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.editor)
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.scroll.setMinimumHeight(16 * 14 + 30)
        pv.addWidget(self.scroll)
        rv.addWidget(pg, 1)

        prg = QGroupBox("Preview (approximate)")
        prl = QHBoxLayout(prg)
        self.preview = PreviewWidget()
        prl.addWidget(self.preview, 1)
        self.play_btn = QPushButton("Play")
        self.play_btn.clicked.connect(self.toggle_play)
        prl.addWidget(self.play_btn)
        rv.addWidget(prg)

        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([200, 950])

        # bottom bar
        bar = QHBoxLayout()
        self.usage = QProgressBar()
        self.usage.setRange(0, MAX_WIDTH)
        self.usage.setFormat("%v / 4096 columns")
        self.usage.setMinimumWidth(190)
        self.usage.setMaximumWidth(240)
        bar.addWidget(self.usage)
        bar.addWidget(QLabel("Brightness"))
        self.brightness = QComboBox()
        self.brightness.addItems(BRIGHTNESS_NAMES)
        self.brightness.currentIndexChanged.connect(self._brightness_changed)
        bar.addWidget(self.brightness)
        bar.addSpacing(12)
        bar.addWidget(QLabel("Device"))
        self.device = QComboBox()
        self.device.setMinimumWidth(220)
        bar.addWidget(self.device)
        rb = QToolButton()
        rb.setText("Refresh")
        rb.clicked.connect(self.refresh_devices)
        bar.addWidget(rb)
        self.addr_box = QWidget()
        al = QHBoxLayout(self.addr_box)
        al.setContentsMargins(0, 0, 0, 0)
        self.addr_mode = QComboBox()
        self.addr_mode.addItems(["Ignore address", "Write address to badge", "Send to address"])
        self.addr_spin = QSpinBox()
        self.addr_spin.setRange(0, 9999)
        self.addr_spin.valueChanged.connect(self._address_changed)
        al.addWidget(self.addr_mode)
        al.addWidget(self.addr_spin)
        bar.addWidget(self.addr_box)
        bar.addStretch(1)
        self.send_progress = QProgressBar()
        self.send_progress.setMaximumWidth(160)
        self.send_progress.setVisible(False)
        bar.addWidget(self.send_progress)
        self.send_btn = QPushButton("Send to badge")
        self.send_btn.setDefault(True)
        self.send_btn.clicked.connect(self.send)
        bar.addWidget(self.send_btn)
        outer.addLayout(bar)
        self.setCentralWidget(root)

    # ----------------------------------------------------------------- state -> UI
    def _apply_project_to_ui(self):
        p = self.project
        self._loading = True
        self.brightness.setCurrentIndex(p.brightness)
        self.addr_box.setVisible(p.address_enabled)
        self.addr_spin.setValue(p.address)
        for w in [self.palette_label] + list(self.palette_buttons.values()):
            w.setVisible(p.color)
        self.text.setAcceptRichText(p.color)
        self.text.setStyleSheet("QTextEdit{background:#2b2b2b;}" if p.color else "")
        self.editor.configure(p.color, p.grid, p.round_dots, p.preview_width)
        for i in range(8):
            self._update_list_item(i)
        self._loading = False
        self.msg_list.setCurrentRow(self.current)
        self.select_message(self.current, force=True)
        self._update_usage()
        self._update_title()

    def _update_title(self):
        name = os.path.basename(self.path) if self.path else "Untitled"
        self.setWindowTitle(f"{'*' if self.dirty else ''}{name} - {APP_NAME}")

    def _mark_dirty(self):
        if not self.dirty:
            self.dirty = True
            self._update_title()

    def _update_list_item(self, i):
        m = self.project.messages[i]
        it = self.msg_list.item(i)
        self.msg_list.blockSignals(True)
        txt = m.text.strip() or ("(drawing)" if m.bitmap.used_width() else "(empty)")
        it.setText(f"{i + 1}.  {txt[:24]}")
        it.setCheckState(Qt.Checked if m.enabled else Qt.Unchecked)
        self.msg_list.blockSignals(False)

    def msg(self) -> Message:
        return self.project.messages[self.current]

    def select_message(self, i, force=False):
        if i < 0 or (i == self.current and not force):
            return
        self.current = i
        m = self.msg()
        p = self.project
        self._loading = True
        self._set_text_runs(m.runs)
        lib_ok = self.fontlib.available and self.fontlib.supports_height(p.height)
        self.rb_bitmap.setEnabled(lib_ok)
        self.rb_bitmap.setToolTip("" if lib_ok else
                                  "Set the font library folder in Settings (needs an 11, 12 or "
                                  "16+ row badge).")
        use_bitmap = m.font_mode == "bitmap" and lib_ok
        self.rb_bitmap.setChecked(use_bitmap)
        self.rb_system.setChecked(not use_bitmap)
        if m.font_family:
            self.family.setCurrentFont(m.font_family)
        self.size.setValue(m.font_size)
        self.bold.setChecked(m.bold)
        self.italic.setChecked(m.italic)
        self.offset.setValue(m.v_offset)
        self.rotate.setChecked(m.rotate_cjk)
        self.mode.setCurrentIndex(m.mode)
        self.speed.setValue(m.speed)
        self.flash.setChecked(m.flash)
        self.border.setChecked(m.border)
        self._update_font_enabled()
        self._loading = False
        if p.color:
            first = m.runs[0][1] if m.runs else RED
            self.set_draw_color(first if first in self.palette_buttons else RED, apply_text=False)
        else:
            self.editor.draw_color = RED
        self.editor.set_bitmap(m.bitmap)
        self.manual_label.setVisible(m.manual_draw)
        self._update_width_label()
        self._refresh_preview()

    def _update_font_enabled(self):
        sys_mode = self.rb_system.isChecked()
        for w in (self.family, self.size, self.bold, self.italic, self.offset):
            w.setEnabled(sys_mode)
        self.rotate.setEnabled(not sys_mode)

    def _set_text_runs(self, runs):
        self.text.blockSignals(True)
        self.text.clear()
        cur = self.text.textCursor()
        for t, c in runs:
            fmt = QTextCharFormat()
            if self.project.color:
                fmt.setForeground(QColor(*COLOR_RGB[c or RED]))
            cur.insertText(t, fmt)
        self.text.setTextCursor(cur)
        self.text.blockSignals(False)

    def _text_runs(self):
        if not self.project.color:
            t = self.text.toPlainText()
            return [[t, RED]] if t else []
        runs = []
        block = self.text.document().begin()
        first = True
        while block.isValid():
            if not first and runs:
                runs[-1][0] += "\n"
            first = False
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid():
                    c = qcolor_to_index(frag.charFormat().foreground().color())
                    if runs and runs[-1][1] == c:
                        runs[-1][0] += frag.text()
                    else:
                        runs.append([frag.text(), c])
                it += 1
            block = block.next()
        return [r for r in runs if r[0]]

    # ----------------------------------------------------------------- events
    def _text_changed(self):
        if self._loading:
            return
        m = self.msg()
        m.runs = self._text_runs()
        if not m.enabled and m.text.strip():
            m.enabled = True
        if not m.manual_draw:
            self._rerender()
        self._update_list_item(self.current)
        self._mark_dirty()

    def _font_changed(self, *_):
        if self._loading:
            return
        m = self.msg()
        m.font_mode = "bitmap" if self.rb_bitmap.isChecked() else "system"
        m.font_family = self.family.currentFont().family()
        m.font_size = self.size.value()
        m.bold = self.bold.isChecked()
        m.italic = self.italic.isChecked()
        m.v_offset = self.offset.value()
        m.rotate_cjk = self.rotate.isChecked()
        self._update_font_enabled()
        if not m.manual_draw:
            self._rerender()
        self._mark_dirty()

    def _display_changed(self, *_):
        if self._loading:
            return
        m = self.msg()
        m.mode = self.mode.currentIndex()
        m.speed = self.speed.value()
        m.flash = self.flash.isChecked()
        m.border = self.border.isChecked()
        self._mark_dirty()
        self._refresh_preview()

    def _list_item_changed(self, item):
        i = self.msg_list.row(item)
        self.project.messages[i].enabled = item.checkState() == Qt.Checked
        self._update_usage()
        self._mark_dirty()

    def _brightness_changed(self, i):
        if not self._loading:
            self.project.brightness = i
            self._mark_dirty()

    def _address_changed(self, v):
        if not self._loading:
            self.project.address = v
            self._mark_dirty()

    def _pixels_edited(self):
        m = self.msg()
        m.manual_draw = True
        if not m.enabled:
            m.enabled = True
        self.manual_label.setVisible(True)
        self._update_list_item(self.current)
        self._update_usage()
        self._update_width_label()
        self._mark_dirty()
        self._preview_timer.start()

    def set_draw_color(self, c, apply_text=True):
        self.editor.draw_color = c
        b = self.palette_buttons.get(c)
        if b:
            b.setChecked(True)
        if self.project.color and apply_text:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(*COLOR_RGB[c]))
            self.text.mergeCurrentCharFormat(fmt)
            self.text.setFocus()
        elif self.project.color:
            self.text.blockSignals(True)
            self.text.setTextColor(QColor(*COLOR_RGB[c]))
            self.text.blockSignals(False)

    def insert_icon(self, key):
        self.text.insertPlainText(f"~{key}")
        self.text.setFocus()

    # ----------------------------------------------------------------- rendering
    def _rerender(self):
        m = self.msg()
        m.bitmap = render.render_message(m, self.project.height, self.fontlib)
        self.editor.set_bitmap(m.bitmap)
        self._update_usage()
        self._update_width_label()
        self._update_list_item(self.current)
        self._preview_timer.start()

    def _rerender_all(self):
        for i, m in enumerate(self.project.messages):
            if not m.manual_draw and m.runs:
                m.bitmap = render.render_message(m, self.project.height, self.fontlib)

    def redraw_from_text(self):
        m = self.msg()
        m.manual_draw = False
        self.manual_label.setVisible(False)
        self._rerender()
        self._mark_dirty()

    def clear_pixels(self):
        m = self.msg()
        m.bitmap.clear()
        m.manual_draw = True
        self.editor.set_bitmap(m.bitmap)
        self._pixels_edited()

    def invert_pixels(self):
        m = self.msg()
        on = self.editor.draw_color if self.project.color else RED
        if m.bitmap.used_width() == 0:
            # Invert a blank message across the badge's visible width.
            w = (self.project.preview_width + 7) // 8 * 8
            for y in range(m.bitmap.height):
                for x in range(w):
                    m.bitmap.set(x, y, on)
        else:
            m.bitmap.invert(on)
        self.editor.set_bitmap(m.bitmap)
        self._pixels_edited()

    def load_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load image", self.settings.value("image_dir", ""),
            "Images (*.png *.bmp *.gif *.jpg *.jpeg *.ico *.webp);;All files (*)")
        if not path:
            return
        self.settings.setValue("image_dir", os.path.dirname(path))
        probe = QImage(path)
        dlg = ImageOptionsDialog(probe.height() > self.project.height, self)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            bm = render.load_image(path, self.project.height, self.project.color,
                                   dlg.scale.isChecked(), dlg.invert.isChecked())
        except Exception as e:
            QMessageBox.warning(self, "Load image", f"Could not load the image:\n{e}")
            return
        m = self.msg()
        m.bitmap = bm
        self.editor.set_bitmap(bm)
        self._pixels_edited()

    def save_image(self):
        m = self.msg()
        if not m.bitmap.used_width():
            QMessageBox.information(self, "Save image", "This message has no pixels to save.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save image", "", "PNG (*.png);;BMP (*.bmp)")
        if path:
            if not os.path.splitext(path)[1]:
                path += ".png"
            render.bitmap_to_image(m.bitmap, self.project.color).save(path)

    def _update_usage(self):
        used = self.project.used_columns()
        self.usage.setValue(min(used, MAX_WIDTH))
        self.usage.setFormat(f"{used} / 4096 columns")
        over = used > MAX_GROUPS_TOTAL * 8 or used > MAX_WIDTH
        self.usage.setStyleSheet("QProgressBar::chunk{background:#c33;}" if over else "")

    def _update_width_label(self):
        self.width_label.setText(f"Width: {self.msg().bitmap.padded_width()} columns")

    def _refresh_preview(self):
        p = self.project
        self.preview.set_source(self.msg().bitmap, self.msg(), p.preview_width, p.color, p.round_dots)

    def toggle_play(self):
        if self.preview.is_playing():
            self.preview.stop()
            self.play_btn.setText("Play")
        else:
            self._refresh_preview()
            self.preview.play()
            self.play_btn.setText("Stop")

    # ----------------------------------------------------------------- devices / sending
    def refresh_devices(self):
        prev = self.device.currentData()
        self.device.clear()
        for d in transport.list_devices():
            self.device.addItem(d.label, d)
        if self.device.count() == 0:
            self.device.addItem("No badge found", None)
        if prev is not None:
            for i in range(self.device.count()):
                d = self.device.itemData(i)
                if d is not None and d.key() == prev.key():
                    self.device.setCurrentIndex(i)

    def _check_content(self) -> bool:
        if self.project.used_columns() == 0:
            QMessageBox.information(self, "Nothing to send",
                                    "Tick at least one message that has text or pixels.")
            return False
        return True

    def _address_args(self):
        if not self.project.address_enabled:
            return protocol.ADDRESS_NONE, 0
        return self.addr_mode.currentIndex(), self.addr_spin.value()

    def send(self):
        if self._thread is not None or not self._check_content():
            return
        dev = self.device.currentData()
        if dev is None:
            self.refresh_devices()
            dev = self.device.currentData()
        if dev is None:
            QMessageBox.warning(self, "No badge", "No badge was found. Plug it in (some badges must "
                                "be switched on, or held in their 'programming' mode), then "
                                "press Refresh.")
            return
        mode, addr = self._address_args()
        if mode == protocol.ADDRESS_WRITE:
            if QMessageBox.question(self, "Write address",
                                    f"Write address {addr} to the badge?\n\n"
                                    "Make sure only one badge is connected.") != QMessageBox.Yes:
                return
        self.send_btn.setEnabled(False)
        self.send_progress.setVisible(True)
        self.send_progress.setValue(0)
        self._thread = QThread(self)
        self._worker = SendWorker(dev, self.project, mode, addr)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._send_progress)
        self._worker.finished.connect(self._send_done)
        self._thread.start()

    def _send_progress(self, done, total):
        self.send_progress.setMaximum(total)
        self.send_progress.setValue(done)

    def _send_done(self, error):
        self._thread.quit()
        self._thread.wait()
        self._thread = None
        self.send_btn.setEnabled(True)
        self.send_progress.setVisible(False)
        if error:
            QMessageBox.critical(self, "Send failed", error)
        else:
            self.statusBar().showMessage("Sent to badge.", 5000)

    def export_led(self):
        if not self._check_content():
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export .led file", "data.led", "LED file (*.led)")
        if path:
            mode, addr = self._address_args()
            n = storage.export_led(self.project, path, mode, addr)
            self.statusBar().showMessage(f"Wrote {n} bytes to {path}", 5000)

    # ----------------------------------------------------------------- files
    def _confirm_discard(self) -> bool:
        if not self.dirty or not self.path:
            return True
        r = QMessageBox.question(self, "Unsaved changes", "Save changes to the current project?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.file_save()
        return r == QMessageBox.Discard

    def _set_project(self, p: Project, path):
        self.preview.stop()
        self.play_btn.setText("Play")
        self.project = p
        self.path = path
        self.dirty = False
        self.current = 0
        self.settings.setValue("last_project", path or "")
        self._apply_project_to_ui()

    def file_new(self):
        if not self._confirm_discard():
            return
        p = Project(height=self.project.height, color=self.project.color,
                    preview_width=self.project.preview_width, grid=self.project.grid,
                    round_dots=self.project.round_dots,
                    address_enabled=self.project.address_enabled)
        for m in p.messages:
            m.font_size = p.height
            m.font_mode = "bitmap" if self.fontlib.supports_height(p.height) else "system"
        p.messages[0].enabled = True
        self._set_project(p, None)

    def file_open(self):
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open project", self.settings.value("project_dir", ""),
                                              f"LED badge project (*{storage.PROJECT_SUFFIX})")
        if not path:
            return
        try:
            p = storage.load_project(path)
        except Exception as e:
            QMessageBox.critical(self, "Open", f"Could not open the project:\n{e}")
            return
        self.settings.setValue("project_dir", os.path.dirname(path))
        self._set_project(p, path)

    def file_save(self) -> bool:
        if not self.path:
            return self.file_save_as()
        try:
            storage.save_project(self.project, self.path)
        except OSError as e:
            QMessageBox.critical(self, "Save", f"Could not save:\n{e}")
            return False
        self.dirty = False
        self._update_title()
        self.statusBar().showMessage(f"Saved {self.path}", 4000)
        return True

    def file_save_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(self, "Save project", self.settings.value("project_dir", ""),
                                              f"LED badge project (*{storage.PROJECT_SUFFIX})")
        if not path:
            return False
        if not path.endswith(storage.PROJECT_SUFFIX):
            path += storage.PROJECT_SUFFIX
        self.path = path
        self.settings.setValue("last_project", path)
        self.settings.setValue("project_dir", os.path.dirname(path))
        return self.file_save()

    # ----------------------------------------------------------------- dialogs
    def open_settings(self):
        dlg = SettingsDialog(self.project, self.fontlib.folder or self.settings.value("fontlib_dir", ""), self)
        if dlg.exec() != QDialog.Accepted:
            return
        old_folder = self.fontlib.folder
        self.settings.setValue("fontlib_dir", dlg.font_folder())
        self._load_fontlib(dlg.font_folder())
        changed = dlg.apply(self.project)
        if changed or old_folder != self.fontlib.folder:
            self._rerender_all()
        self._mark_dirty()
        self._apply_project_to_ui()

    def show_tips(self):
        QMessageBox.information(self, "Tips", (
            "<b>Messages</b>: the badge holds 8 messages. Tick the ones to send.<br><br>"
            "<b>Icons</b>: click an icon button or type <tt>~0</tt> to <tt>~f</tt> in the text. "
            "Type <tt>~~</tt> for a plain tilde.<br><br>"
            "<b>Drawing</b>: left button draws, right button erases. Once you draw, the text no "
            "longer redraws the pixels; use <i>Redraw from text</i> to start over.<br><br>"
            "<b>Colour badges</b>: select text and click a colour to colour it. The selected "
            "colour is also the drawing colour.<br><br>"
            "<b>Animation mode</b>: load an animated GIF; frames are placed 48 columns apart.<br><br>"
            "<b>Pixel fonts</b>: the badge's own Chinese, Japanese, Korean and ASCII pixel fonts "
            "can be used by pointing Settings at the 'fontlib' folder of the original installer."))

    def show_about(self):
        AboutDialog(self).exec()

    def closeEvent(self, ev):
        if self._thread is not None:
            QMessageBox.information(self, "Busy", "Wait for the transfer to finish.")
            ev.ignore()
            return
        if self.path and self.dirty:
            if not self._confirm_discard():
                ev.ignore()
                return
        try:
            storage.save_project(self.project, self.session_path)
        except OSError:
            pass
        self.settings.setValue("geometry", self.saveGeometry())
        ev.accept()
