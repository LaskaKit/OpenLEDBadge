# Copyright (C) 2026 LaskaKit
# SPDX-License-Identifier: GPL-3.0-or-later
"""About dialog: logo, links, licence and third-party notices."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QTabWidget,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, COMPANY, PRODUCT_URL, WEBSITE_URL, __version__, resource_path


def _read(name: str) -> str:
    try:
        with open(resource_path(name), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return f"({name} is missing from this build.)"


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)

        about = QWidget()
        al = QVBoxLayout(about)
        logo = QLabel()
        pm = QPixmap(resource_path("logo.png"))
        if not pm.isNull():
            logo.setPixmap(pm.scaledToWidth(480, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        al.addWidget(logo)
        text = QLabel(
            f"<h2>{APP_NAME} {__version__}</h2>"
            "<p>Programs LED name badges over USB or a serial port.</p>"
            f"<p>Copyright &copy; 2026 {COMPANY}</p>"
            f'<p><a href="{WEBSITE_URL}">www.laskakit.cz</a><br>'
            f'<a href="{PRODUCT_URL}">LED badge on laskakit.cz</a></p>'
            "<p>This program is free software: you can redistribute it and/or modify it under "
            "the terms of the GNU General Public License as published by the Free Software "
            "Foundation, either version 3 of the License, or (at your option) any later "
            "version. It is distributed in the hope that it will be useful, but WITHOUT ANY "
            "WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A "
            "PARTICULAR PURPOSE. See the License tab for details.</p>"
            "<p><small>The LaskaKit name, the LaskaKit logo and other laskakit.cz trademarks "
            "are not covered by the GPL and may not be used without permission.</small></p>")
        text.setWordWrap(True)
        text.setOpenExternalLinks(True)
        text.setTextInteractionFlags(Qt.TextBrowserInteraction)
        text.setAlignment(Qt.AlignHCenter)
        al.addWidget(text)
        al.addStretch(1)
        tabs.addTab(about, "About")

        for title, name in (("License", "LICENSE.txt"), ("Third-party software", "THIRD_PARTY_NOTICES.txt")):
            view = QPlainTextEdit(_read(name))
            view.setReadOnly(True)
            view.setLineWrapMode(QPlainTextEdit.NoWrap)
            tabs.addTab(view, title)

        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
