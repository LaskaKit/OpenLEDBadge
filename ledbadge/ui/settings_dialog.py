# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""Badge and application settings."""

from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QVBoxLayout)

from ..core.fontlib import FontLibrary
from ..core.model import MAX_HEIGHT, MIN_HEIGHT

PRESETS = [   # name, rows, colour, columns (None = keep)
    ("LaskaKit LED badge (11 x 46, single colour)", 11, False, 46),
    ("11 rows, single colour", 11, False, None),
    ("12 rows, single colour", 12, False, None),
    ("16 rows, single colour", 16, False, None),
    ("11 rows, colour (RGB)", 11, True, None),
    ("12 rows, colour (RGB)", 12, True, None),
    ("16 rows, colour (RGB)", 16, True, None),
    ("Custom", None, None, None),
]


class SettingsDialog(QDialog):
    def __init__(self, project, font_dir: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        lay = QVBoxLayout(self)

        badge = QGroupBox("Badge")
        f = QFormLayout(badge)
        self.preset = QComboBox()
        for name, *_ in PRESETS:
            self.preset.addItem(name)
        self.rows = QSpinBox()
        self.rows.setRange(MIN_HEIGHT, MAX_HEIGHT)
        self.rows.setValue(project.height)
        self.color = QCheckBox("Colour (RGB) badge")
        self.color.setChecked(project.color)
        f.addRow("Type", self.preset)
        f.addRow("Rows (pixels high)", self.rows)
        f.addRow("", self.color)
        self.preset.currentIndexChanged.connect(self._preset_changed)
        self.rows.valueChanged.connect(self._sync_preset)
        self.color.toggled.connect(self._sync_preset)
        lay.addWidget(badge)

        prev = QGroupBox("Display")
        f = QFormLayout(prev)
        self.cols_spin = QSpinBox()
        self.cols_spin.setRange(8, 256)
        self.cols_spin.setValue(project.preview_width)
        self.cols_spin.setToolTip("Number of LED columns on your badge (LaskaKit badge: 46).")
        self.grid = QCheckBox("Show 8-column grid in the editor")
        self.grid.setChecked(project.grid)
        self.dots = QComboBox()
        self.dots.addItems(["Round", "Square"])
        self.dots.setCurrentIndex(0 if project.round_dots else 1)
        f.addRow("Badge width (columns)", self.cols_spin)
        self.cols_spin.valueChanged.connect(self._sync_preset)
        self._sync_preset()
        f.addRow("", self.grid)
        f.addRow("LED style", self.dots)
        lay.addWidget(prev)

        adv = QGroupBox("Sending")
        f = QFormLayout(adv)
        self.address = QCheckBox("Show badge address options (for addressable badges)")
        self.address.setChecked(project.address_enabled)
        self.security = QSpinBox()
        self.security.setRange(0, 255)
        self.security.setValue(project.security_code)
        self.security.setToolTip("Byte 44 of the USB header. Leave at 0 unless your badge needs it.")
        f.addRow("", self.address)
        f.addRow("Security code", self.security)
        lay.addWidget(adv)

        fonts = QGroupBox("Badge bitmap fonts (optional)")
        v = QVBoxLayout(fonts)
        row = QHBoxLayout()
        self.font_dir = QLineEdit(font_dir)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        row.addWidget(self.font_dir)
        row.addWidget(browse)
        v.addLayout(row)
        self.font_status = QLabel()
        self.font_status.setWordWrap(True)
        v.addWidget(self.font_status)
        self.font_dir.textChanged.connect(self._check_fonts)
        self._check_fonts()
        lay.addWidget(fonts)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _preset_changed(self, i):
        _, rows, color, cols = PRESETS[i]
        widgets = (self.rows, self.color, self.cols_spin)
        for w in widgets:
            w.blockSignals(True)
        if rows is not None:
            self.rows.setValue(rows)
            self.color.setChecked(color)
        if cols is not None:
            self.cols_spin.setValue(cols)
        for w in widgets:
            w.blockSignals(False)
        self._sync_preset()

    def _sync_preset(self, *_):
        idx = len(PRESETS) - 1
        width = self.cols_spin.value()
        for i, (_, rows, color, cols) in reversed(list(enumerate(PRESETS))):
            if rows == self.rows.value() and color == self.color.isChecked() and cols in (None, width):
                idx = i
        self.preset.blockSignals(True)
        self.preset.setCurrentIndex(idx)
        self.preset.blockSignals(False)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Folder with ASC11, HZK16, ... files",
                                             self.font_dir.text())
        if d:
            self.font_dir.setText(d)

    def _check_fonts(self):
        path = self.font_dir.text().strip()
        if not path:
            self.font_status.setText(
                "Not set. Text is drawn with your system fonts. To use the badge's own pixel "
                "fonts, point this at the 'fontlib' folder extracted from the original installer.")
            return
        lib = FontLibrary(path)
        if lib.available:
            sizes = [str(h) for h in (11, 12, 16) if lib.supports_height(h)]
            self.font_status.setText(f"Font library found (sizes: {', '.join(sizes)}).")
        else:
            self.font_status.setText("No font library files (ASC11, HZK16, ...) found in this folder.")

    def apply(self, project):
        """Copy values into the project. Returns True if the badge geometry changed."""
        geometry_changed = (project.height != self.rows.value() or project.color != self.color.isChecked())
        project.color = self.color.isChecked()
        if project.height != self.rows.value():
            project.set_height(self.rows.value())
        project.preview_width = self.cols_spin.value()
        project.grid = self.grid.isChecked()
        project.round_dots = self.dots.currentIndex() == 0
        project.address_enabled = self.address.isChecked()
        project.security_code = self.security.value()
        return geometry_changed

    def font_folder(self) -> str:
        return self.font_dir.text().strip()
